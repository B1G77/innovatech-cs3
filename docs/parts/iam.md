---
title: Innovatech Case Study 3: IAM implementation report
subtitle: Access for people: AWS IAM, Kubernetes RBAC and Keycloak
author: Gonçalo Garcia Queiroz Barradas
date: 30 November 2026
---

I used AI to complement my work on this document, within the amber zone of the Fontys AI policy. I reviewed all of its output myself, and the AI usage log in docs/ai-usage-log.md records each session.

Three layers decide what a person may do (Architecture Design §5, FR-16, NFR-02). Each layer has its own roles, and each role fits one job. No person holds a personal access key or a personal admin certificate without an expiry.

| Layer | Who | Where it is defined |
|---|---|---|
| AWS account | Platform admins, platform developers, auditors | `terraform/iam` |
| Kubernetes cluster | The same people, once they reach the API | `k8s/rbac/rbac.yaml` |
| Applications (portal, desktop, Grafana) | Employees | Keycloak realm `innovatech`, see `docs/parts/identity.md` |

## 1. AWS IAM roles

The Fontys sandbox gives every student one IAM Identity Center (SSO) role. Inside the account, `terraform/iam` adds three roles for people. I sign in through SSO and assume the role for the job I am doing.

| Role | Job | Permissions |
|---|---|---|
| `innovatech-cs3-platform-admin` | IT admin | AWS `PowerUserAccess`, plus IAM for names that start with `innovatech-` (Terraform creates the CS3 roles) and the GitHub OIDC provider |
| `innovatech-cs3-developer` | Platform developer | AWS `ReadOnlyAccess` without data reads, plus a Session Manager port forward to the k3s server only |
| `innovatech-cs3-read-only` | Auditor, teacher | AWS `ReadOnlyAccess` without data reads |

"Without data reads" means an explicit Deny on three things that `ReadOnlyAccess` allows: objects in the Terraform state bucket (the state holds generated passwords), SSM parameter values under `/innovatech/` (the k3s join token), and Secrets Manager values. Readers see the configuration but not these values.

The developer's tunnel permission allows `ssm:StartSession` with the document `AWS-StartPortForwardingSession`, on an instance tagged `Role=k3s-server`. The condition `ssm:SessionDocumentAccessCheck` stops a session that names no document, because such a session would open a shell. The developer may end and resume their own sessions and no others. A developer gets no Run Command and no shell on any node.

The workflow roles (one per Lambda, one for the state machines) follow the same rule; `docs/parts/automation.md` lists them. The pipeline role for GitHub Actions lives in `terraform/identity`.

### 1.1 Trust and MFA

All three roles trust the account, with the condition that the caller's ARN matches `role/aws-reserved/sso.amazonaws.com/*/AWSReservedSSO_*`. Only an SSO session of this account can assume them; an IAM user or a workload role cannot. A session lasts one hour.

MFA happens at the SSO sign-in (the Fontys login). IAM does not set `aws:MultiFactorAuthPresent` on a role assumed from an SSO session, so a trust-policy MFA condition would lock out all users. The sandbox offers one SSO permission set per student, so in this project I can assume each role from that one SSO session. In a real Innovatech account, IAM Identity Center would map each group (IT admins, developers, auditors) to its own permission set, and these roles would trust only the matching set.

### 1.2 Using a role from the CLI

Add a profile per role to `~/.aws/config` and use it like any other profile:

```ini
[profile cs3-developer]
role_arn       = arn:aws:iam::286439316079:role/innovatech-cs3-developer
source_profile = Goncalo
region         = eu-central-1
```

```bash
aws sts get-caller-identity --profile cs3-developer   # shows assumed-role/innovatech-cs3-developer/...
```

## 2. Kubernetes RBAC

The cluster API has no public endpoint. To reach it you need the IAM tunnel permission above, so AWS IAM decides who reaches Kubernetes. Inside the cluster, RBAC decides what that person may do. `k8s/rbac/rbac.yaml` binds roles to groups and not to single users:

| Group | Binding | May |
|---|---|---|
| `innovatech:it-admin` | ClusterRoleBinding to `cluster-admin` | Everything |
| `innovatech:developer` | RoleBinding to the built-in `view` role in `hr-portal` and `hr-test` | Read workloads, services, config maps and events in those two namespaces. No Secrets, no changes |
| `innovatech:auditor` | ClusterRoleBinding to `innovatech-auditor` | Read configuration in the whole cluster: namespaces, nodes, workloads, network policies, RBAC. No Secrets and no pod logs (logs may hold personal data; auditors read the masked copy in CloudWatch) |

The deploy hook `scripts/deploy.d/60-lifecycle.sh` applies the file at every session start. `scripts/verify.sh` checks the result with `kubectl auth can-i` for each group: the allowed action answers yes, the forbidden one no.

### 2.1 How a person gets a kubeconfig with their group

k3s signs client certificates through the Kubernetes CertificateSigningRequest API. The group comes from the Organization (`O=`) field. An IT admin issues the certificate; the private key never leaves the person's machine.

1. The person creates a key and a request, with their name and group:

   ```bash
   openssl req -new -newkey rsa:2048 -nodes -keyout ~/.kube/cs3.key \
     -subj "/CN=jan.developer/O=innovatech:developer" -out cs3.csr
   ```

2. The IT admin submits and approves it, valid for 24 hours:

   ```bash
   kubectl apply -f - <<EOF
   apiVersion: certificates.k8s.io/v1
   kind: CertificateSigningRequest
   metadata: {name: jan.developer}
   spec:
     request: $(base64 < cs3.csr | tr -d '\n')
     signerName: kubernetes.io/kube-apiserver-client
     expirationSeconds: 86400
     usages: [client auth]
   EOF
   kubectl certificate approve jan.developer
   kubectl get csr jan.developer -o jsonpath='{.status.certificate}' | base64 -d > cs3.crt
   kubectl delete csr jan.developer
   ```

3. The person opens the tunnel with their IAM role and builds a kubeconfig. The cluster CA comes from the admin's kubeconfig (`certificate-authority-data`), and it is public:

   ```bash
   aws ssm start-session --profile cs3-developer --target <server instance id> \
     --document-name AWS-StartPortForwardingSession --parameters portNumber=6443,localPortNumber=6443 &
   kubectl config set-cluster cs3 --server=https://127.0.0.1:6443 --certificate-authority=cs3-ca.crt --embed-certs
   kubectl config set-credentials jan --client-certificate=cs3.crt --client-key=$HOME/.kube/cs3.key --embed-certs
   kubectl config set-context cs3 --cluster=cs3 --user=jan && kubectl config use-context cs3
   kubectl -n hr-portal get pods        # allowed
   kubectl -n hr-portal get secrets     # Forbidden
   ```

Kubernetes cannot revoke a client certificate, so the short lifetime is the control. A certificate stops working after 24 hours. A person who leaves loses the IAM role at once, and with it the tunnel. The next step in §5.2 replaces certificates with OIDC on the k3s API server: Keycloak groups then map to these same RBAC groups, and people need no certificate.

`scripts/kubeconfig.sh` fetches the k3s admin kubeconfig and is for the platform admin alone. It needs a Session Manager command session on the server, which the developer role does not allow.

## 3. Keycloak roles (summary)

Employees have no access to AWS or Kubernetes. Keycloak realm `innovatech` holds their identities; the full design is in `docs/parts/identity.md`.

| Keycloak group | Realm role | Portal | Desktop | Grafana |
|---|---|---|---|---|
| `hr` | `hr-admin`, `employee` | Onboard, offboard, read all employees | Own workstation | No |
| `developer` | `employee` | Own record | Own workstation | No |
| `finance` | `employee` | Own record | Own workstation | No |
| `it-admin` | `it-admin`, `employee` | Everything, plus the audit log | Own workstation | Admin |

The onboarding workflow creates each user in the group of their role, with a temporary password that IT hands over, and a password change and TOTP setup required at the first login. Offboarding disables the user and ends their sessions; after 30 days the anonymisation job deletes the user (`docs/parts/automation.md`).
