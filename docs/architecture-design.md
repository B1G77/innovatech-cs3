---
title: Innovatech Case Study 3: Architecture Design
subtitle: Container platform, identity and access, Zero Trust, data and the IaC foundation
author: Gonçalo Garcia Queiroz Barradas
date: 2 December 2026
---

I used AI to complement my work on this document, within the amber zone of the Fontys AI policy. I reviewed all of its output myself, and the AI usage log in docs/ai-usage-log.md records each session.

## 1. Overview

![Figure 1. Logical architecture: services in AWS, workstations in the Fontys netlab](diagrams/architecture.png)

The solution has two locations. **AWS (eu-central-1)** runs everything that can run in the cloud: the container platform with the HR portal, the identity provider and the remote-desktop gateway, the lifecycle workflow, the database, logging, monitoring and cost control. **The Fontys netlab on vSphere** ("the office" from Case Study 2) runs the employee workstations, because they are virtual desktops that an employee uses every day. A site-to-site VPN from Case Study 2 joins the two.

| Part | Choice |
|---|---|
| Container platform | k3s (lightweight Kubernetes) on EC2: 1 server + 2 agents |
| Identity provider | Keycloak, in the cluster; it writes every account to the office directory `dc01` (Samba AD), so the workstations sign in with the same account (section 5.5, added 2 December 2026) |
| Desktop access | Apache Guacamole (remote desktop in the browser, login through Keycloak) |
| Lifecycle workflow | AWS Step Functions + Lambda; workstation build through Systems Manager Run Command |
| Database | Amazon RDS for PostgreSQL 18, gp2, in its own persistent Terraform root |
| Logs / metrics / cost | Fluent Bit → CloudWatch Logs; Prometheus + Grafana; Budgets + Cost Explorer |
| Workstations | VMs on vSphere: Windows 10 for HR and Finance, Ubuntu Desktop 24.04 for Developer and IT. mgmt01 clones them and joins them to the domain; SSM State Manager applies the baseline (Ansible on Ubuntu, PowerShell on Windows) |
| Flavor | None, confirmed: I spend all my time on the core assignment |

## 2. Platform choice

### 2.1 Why not a managed Kubernetes service

The core assignment says "managed service, node pools". On AWS that is EKS. The sandbox account's service control policy **denies every EKS action in every region**. I proved it on 11 and 16 November with a read-only probe that created nothing (`scripts/probe-sandbox.sh`, output in `docs/evidence/raw/`).

| Service | Probe result | Consequence |
|---|---|---|
| EKS (list, create cluster, create node group) | Denied by SCP, also in 4 other regions | No managed Kubernetes in AWS |
| RDS PostgreSQL gp2 (single and Multi-AZ) | Allowed | Managed database possible, failover test possible |
| RDS gp3 | Denied | gp2 for the database |
| EC2, EBS gp3, ALB, NAT gateway | Allowed | Self-managed cluster possible |
| IAM roles, OIDC provider, SSM, Secrets Manager, Step Functions, CloudFront, Budgets | Allowed | The rest of the design stands |

### 2.2 Options considered

| Option | For | Against |
|---|---|---|
| **k3s on EC2** (chosen) | Allowed in the sandbox; Canvas calls k3s "recommended for learning" and allows any Kubernetes platform; same cloud as identity, data, logs and cost; no control-plane fee | Control plane is self-managed (patching, backups of the server) |
| Kubernetes on netlab vSphere | No AWS cost | No managed database, load balancer or cost data next to it; netlab capacity |
| Managed Kubernetes in another cloud (GKE, AKS) | The provider manages the whole service | Second cloud for identity, network and cost; student credit limits |
| Amazon ECS | Managed, allowed | Not Kubernetes; the course material is Kubernetes |

**Decision (18 Nov):** I chose k3s on EC2, because the sandbox allows it, it keeps the cluster in the same cloud as identity, data, logs and cost, and it has no control-plane fee. The next table lists what a managed service would add and how my design covers it.

| Managed EKS gives | Here |
|---|---|
| Managed, highly available control plane | One server node, separate from the workloads; everything it holds also exists in Git or RDS, so Terraform rebuilds it |
| Managed node groups | Two agent nodes in two zones, defined in Terraform (one "node pool"); more pools = another map entry |
| IAM-integrated access (access entries) | Access to the API only through an SSM tunnel, which is an IAM permission (section 5) |
| VPC CNI, load-balancer controller | Flannel + k3s's built-in network-policy controller; Terraform creates the ALB |

## 3. Network design

![Figure 2. Network design with AWS architecture icons](diagrams/network-aws.png)

### 3.1 Address plan

| Network | Range | Notes |
|---|---|---|
| VPC innovatech-cs3 | 10.50.0.0/16 | CS2 uses 10.30/16 and 10.40/16 behind the same office VPN, so CS3 must not overlap |
| Public subnets (zone a, b) | 10.50.0.0/24, 10.50.1.0/24 | NAT gateway, load balancer. No instance gets a public IP |
| Private app subnets | 10.50.10.0/24, 10.50.11.0/24 | k3s nodes; server fixed at 10.50.10.10; internet only through the NAT gateway |
| Private data subnets | 10.50.20.0/24, 10.50.21.0/24 | RDS; **no route to the internet** |
| Kubernetes pods / services | 10.42.0.0/16 / 10.43.0.0/16 | k3s defaults, internal to the cluster |
| Office (Fontys netlab) | 10.10.10.0/24 workstations, 10.10.20.0/24 servers, 192.168.121.0/24 WAN | Behind fw01; reached through the site-to-site VPN |

### 3.2 Traffic that is allowed

The design denies all other traffic (section 6.3 lists the controls per layer).

1. Browser → CloudFront (HTTPS, `*.cloudfront.net` certificate) → load balancer (HTTP 80, only from CloudFront's managed prefix list) → Traefik on a NodePort of the agents.
2. k3s nodes and lifecycle Lambdas → RDS 5432 (security group `db` allows the `nodes` and Lambda security groups).
3. Guacamole → workstation RDP 3389, through the VPN and fw01, only for workstations that passed their baseline.
4. Systems Manager ← agents on the nodes and on the office VMs (outbound HTTPS only; no inbound ports).
5. Nodes → internet through the NAT gateway (images, packages). The data subnets have no internet route.

### 3.3 Connection to the office

The design reuses the site-to-site VPN of Case Study 2: two IPsec tunnels with BGP between an AWS virtual private gateway and fw01 behind the Fontys NAT. For CS3 the VPN terminates on a virtual private gateway on the CS3 VPC (resource `aws_vpn_gateway` "office" in `terraform/network/vpn.tf`), and fw01 learns 10.50.0.0/16 over BGP. There is no Transit Gateway in between, because CS2 is no longer needed once CS3 takes over the office (spec D12).

**Known gap:** the hop CloudFront → load balancer is plain HTTP, because there is no domain name for a certificate on the load balancer. The load balancer accepts this hop only from CloudFront's address ranges, and the cluster still checks the identity tokens. With a domain, the fix is an ACM certificate on the ALB and HTTPS end to end.

## 4. Container platform

### 4.1 Nodes ("node pools")

| Node | Type | Subnet | Role |
|---|---|---|---|
| k3s server | t3.small, 20 GB gp3 | app, zone a, 10.50.10.10 | Control plane only: tainted `CriticalAddonsOnly=true:NoExecute`, so draining a worker never takes the API down |
| k3s agent 1 | t3.medium, 30 GB gp3 | app, zone a | Workloads |
| k3s agent 2 | t3.medium, 30 GB gp3 | app, zone b | Workloads |

All nodes: Ubuntu 24.04, encrypted disks, IMDSv2 with hop limit 1 (pods cannot borrow the node's IAM role), no SSH key, no public IP. `scripts/deploy.sh` creates the cluster at the start of a working session and `scripts/destroy.sh` destroys it at the end; network and database persist.

### 4.2 Networking inside the cluster

- **CNI:** Flannel (k3s default, VXLAN between nodes, allowed by the `nodes` security group, which only admits itself).
- **NetworkPolicy:** k3s's built-in policy controller enforces it. Every application namespace (and `default`) starts with **default deny** (ingress and egress) plus DNS; a named policy next to the workload opens each other path (example: `allow-db-egress` for pods labelled `db-access=true` to the data subnets on 5432).
- **Ingress:** Traefik (bundled with k3s) behind the ALB; path routing on the CloudFront host name: `/` portal, `/api` API, `/auth` Keycloak, `/desktop` Guacamole.

### 4.3 Namespaces

I created each namespace in the same change as the component that uses it.

| Namespace | Contents | Pod Security |
|---|---|---|
| `hr-portal` | Portal frontend (static, nginx) + API (Python): production | restricted |
| `hr-test` | The same application: acceptance (DTAP) | restricted |
| `identity` | Keycloak | baseline |
| `desktop` | Guacamole web + guacd | baseline |
| `observability` | Prometheus, Grafana, Alertmanager, Fluent Bit | privileged |

### 4.4 Storage classes

| Data | Storage | Why (P3-13) |
|---|---|---|
| Employees, audit log, Keycloak and Guacamole databases | RDS PostgreSQL, gp2, encrypted, 7 days of backups | Relational, must survive any cluster rebuild; managed backups and failover |
| Node disks | EBS gp3 | Cheaper per GB and faster baseline than gp2; allowed for EC2 |
| Prometheus data | k3s `local-path` StorageClass (node disk) | Short-lived metrics, rebuilt every session; the cheapest option. I add the EBS CSI driver with a gp3 StorageClass only if a volume must survive a node loss |
| Terraform state, log archive | S3 (versioned, encrypted, lifecycle rules) | Object data, pennies per GB |
| Workstation disks | vSphere thin-provisioned disks | Space used only as written |

## 5. Identity and access management

Three layers, each with its own identities and roles (P3-09, P3-10).

### 5.1 Cloud (AWS IAM): who manages the platform

The sandbox gives one SSO role per student. Inside the account, I separate the jobs with IAM roles.

| IAM role | Who / what | Can |
|---|---|---|
| `platform-admin` | Me, as IT admin | Everything in the CS3 resources |
| `developer` | A developer | Read the platform; open the SSM tunnel to the cluster API; no IAM or network changes |
| `read-only` | Auditor, teacher | Read-only (`ReadOnlyAccess`) |
| `pipeline` | GitHub Actions through OIDC (no stored keys) | Push portal images to ECR on `main` |
| `innovatech-cs3-node` (built) | The k3s nodes | `AmazonSSMManagedInstanceCore` + `ssm:GetParameter` on the join token. Note: the managed policy itself allows `ssm:GetParameter(s)` on every parameter; a scoped replacement is Phase 2 work (§11) |
| Workflow roles | Step Functions, Lambda | Only the actions of their step (e.g. `ssm:SendCommand` on the management VM only) |

### 5.2 Kubernetes: who manages the cluster

The cluster has no public API endpoint. `scripts/kubeconfig.sh` fetches the kubeconfig through SSM and opens a port-forward to `localhost:6443`. **An IAM permission controls who may open that tunnel**, so cloud RBAC decides who reaches Kubernetes at all. Inside the cluster, Kubernetes RBAC applies. Platform admins get `cluster-admin`, and auditors get `innovatech-auditor`. Developers get `view` in `hr-test` and `hr-portal` and change workloads only through Git and the pipeline. I chose `view` over `edit`, because `edit` would let them read the acceptance Secrets, which share the portal's OIDC client, and relax the NetworkPolicies. The next step, planned for Phase 2, binds these roles to Keycloak groups through OIDC on the k3s API server, so admins need no personal client certificates.

### 5.3 End users: Keycloak as the central identity provider

I chose Keycloak as the central identity provider, with realm `innovatech`.

| Keycloak group (= role profile) | Realm role (portal rights) | Workstation apps |
|---|---|---|
| `hr` | `hr-admin`: onboard, offboard, see all employees | LibreOffice Writer, Thunderbird, portal bookmark |
| `developer` | `employee`: own record | VS Code, git, Docker CLI |
| `finance` | `employee`: own record | LibreOffice Calc, GnuCash |
| `it-admin` (MFA) | `it-admin`: everything + audit log | Admin tools |

Clients: `hr-portal` (OIDC, authorisation code + PKCE), `guacamole` (OIDC), `grafana` (OIDC). Every account uses MFA (TOTP), set at first login (section 8). Access tokens live 5 minutes, so an offboarded user loses access within one token lifetime; the portal API also checks the employee status in the database on every request.

### 5.4 Accounts at a glance: privileges, reachability and where the data lives

The design meeting of 23 November 2026 gave this feedback: show what each type of account may do and reach, and say whether user information sits in a database or on the machines.

**Where user information lives**

| Information | Stored in | Local copy |
|---|---|---|
| Login: user name, password hash, MFA secret, group | Keycloak, database `keycloak` on RDS | `dc01` holds the account, password hash and groups that Keycloak writes to it (section 5.5); no MFA secret |
| HR record: name, e-mail, department, role, status | Table `employees`, database `hr` on RDS (built) | None |
| Who did what, and when | Table `audit_log`, database `hr` on RDS (built) | None |
| Desktop connection of each employee | Guacamole, database `guacamole` on RDS | None |
| Operating-system account on the workstation | The employee's directory account in `dc01` (section 5.5). Until 2 December: a local account per VM with a random password that only Guacamole held | Cached sign-in on the VM only |
| Platform admins | AWS IAM Identity Center (the sandbox SSO) | None |

I keep user information central. Keycloak holds every login and the `hr` database holds every employee record. The workstations use the same account through the directory `dc01`, which Keycloak fills (section 5.5). IT or the offboarding workflow disables the user once, in Keycloak, and Keycloak writes that to the directory. During offboarding, the portal checks the employee status on each request, the workflow ends desktop access and it archives the powered-off VM. I considered two other options. Local accounts in every system is the as-is problem (PP3), so I rejected it. The first version kept a local account on each workstation and named a directory server as an option for later. The design review of 2 December 2026 showed that this leaves the workstation accounts outside the central identity, so section 5.5 adds the directory.

**Privileges per account type**

| | HR staff | Developer | Finance | IT admin |
|---|---|---|---|---|
| HR portal | Onboard, offboard, read all employees | Read own record | Read own record | Everything, plus the audit log |
| Own desktop in the browser | Yes | Yes | Yes | Yes |
| Applications on the desktop | Writer, Thunderbird, portal bookmark | VS Code, git, Docker CLI | Calc, GnuCash | Admin tools |
| Administrator rights (`sudo`) on the workstation | No | No | No | Yes |
| MFA | TOTP | TOTP | TOTP | TOTP |
| Grafana | No | No | No | Admin |
| AWS console and CLI | No | No | No | `platform-admin` through SSO |
| Kubernetes | No | No | No | `cluster-admin` through the SSM tunnel |
| vCenter | No | No | No | Yes, from the Fontys network |

"Developer" here is an Innovatech employee who writes software. That profile gets no rights on the CS3 platform itself; the `developer` IAM role in section 5.1 belongs to a platform developer.

**Reachability per account type**

| Target (port) | HR staff | Developer | Finance | IT admin | Enforced by |
|---|---|---|---|---|---|
| Portal and login page (HTTPS 443) | Yes | Yes | Yes | Yes | CloudFront; the ALB accepts CloudFront only |
| Own workstation (RDP 3389 through Guacamole) | Own only | Own only | Own only | Own only | One Guacamole connection per user; fw01 lets RDP in from the cluster only |
| Another employee's workstation | No | No | No | No (I made this decision on 27 November 2026) | Guacamole grants access only to the user's own connection. Each workstation's host firewall drops direct connections from peers |
| Database (5432) | Through the portal API only | Through the portal API only | Through the portal API only | Through `scripts/psql.sh` in the cluster | `sg db` accepts the cluster nodes and the Lambda group. In `hr-portal`, NetworkPolicy allows database access only for `db-access` pods |
| Cluster API (6443) | No | No | No | SSM tunnel | IAM; no public endpoint |
| Internet from the workstation | HTTP/HTTPS through fw01 after quarantine | Same | Same | Same | fw01 nftables |

**How I show it.** Phase 2 added one invented test account per type (`test-hr`, `test-developer`, `test-finance`, `test-it`) and a check in `scripts/verify.sh` for each table row: the allowed action succeeds, and the forbidden one returns HTTP 403 or a BLOCKED probe, the same way the hr-test check proves the database segmentation.

### 5.5 Central directory for the workstations (revision of 2 December 2026)

The design review of 2 December 2026 found a gap. Keycloak gives single sign-on to the portal, Guacamole and Grafana, but mgmt01 gave every workstation a local account that Keycloak did not know. IT could not see, reset or disable those accounts in one place. I add a central directory, `dc01`, and connect Keycloak and mgmt01 to it. Keycloak stays the one place where IT creates, changes and disables an account.

| Part | Design |
|---|---|
| Directory | `dc01`: a Samba Active Directory domain controller at 10.10.20.30, in the office server subnet. Internal domain `corp.innovatech.test`, which needs no public domain name. Organisational units `Employees`, `Workstations` and `Groups` |
| Keycloak to the directory | The realm `innovatech` gets an LDAP user federation in edit mode WRITABLE with "sync registrations" on. The user that the onboarding Lambda creates in Keycloak lands in `Employees`; group mappers write the four groups, and the MSAD account-controls mapper writes the enabled flag. Keycloak connects with LDAPS 636 over the VPN and trusts the `dc01` certificate through its truststore |
| Password | The directory account starts without a password, so it stays disabled until the employee sets the password at the first Keycloak login. Keycloak writes it to the directory over LDAPS and the account becomes active; from then on the portal, Guacamole, Grafana and the desktop share one account and one password. The directory must accept every password that Keycloak accepts. Samba AD demands complexity by default, so the realm policy `length(12) and notUsername and notEmail` gets `upperCase(1) and lowerCase(1) and digits(1)` added. MFA stays in Keycloak |
| mgmt01 | Joins the domain itself, so IT admins sign in to it with their directory account. The join account `svc-join` (password in Secrets Manager, rights on the unit `Workstations` only) creates the computer account `ws-<id>` in the right unit. The first settings then join the VM: `Add-Computer` on Windows, `realm join` with SSSD on Ubuntu. Offboarding deletes the computer account |
| Work files at offboarding | mgmt01 no longer knows the employee's password, so it packs the work folders with the service account `svc-ws-ops`: local administrator on the workstations only, denied remote-desktop sign-in, password in Secrets Manager. It keeps local sign-in, because VMware Tools guest operations need it. Windows copies with `robocopy /B` (backup rights) |
| Who may sign in | Only the employee of that workstation, the group `it-admin` and `svc-ws-ops` (no remote desktop): a group policy per computer on Windows, `realm permit` on Ubuntu. The group `it-admin` gets local administrator rights (`sudo` on Ubuntu) |
| Guacamole | Keeps the Keycloak sign-in with MFA. The connection uses the employee's directory account. RDP cannot take a Keycloak token, so the desktop asks for the same password once per session, and Guacamole stores no workstation password |
| Firewall (fw01) | From the workstations 10.10.10.0/24 to `dc01`: DNS 53, Kerberos 88 and 464, LDAP 389, LDAPS 636, global catalog 3268, SMB 445, NTP 123, RPC 135 and 49152-65535. From the app subnets 10.50.10.0/23 to `dc01`: LDAPS 636 only. The workstations use `dc01` as DNS server, which forwards other names to the office resolver |

I compared three other options. FreeIPA gives Linux a central login, but a Windows desktop cannot join it without a trust to Active Directory. AWS Managed Microsoft AD bills two domain controllers per hour, more than the whole CS3 budget. A Keycloak-only login module on the workstations exists for Linux but not for the Windows desktops. Samba AD serves both desktop types, is open source (GPL v3) and runs as one more VM in the netlab.

**Status.** Not built yet. The build order: `dc01` (an Ansible role), the fw01 rules, the Keycloak federation in the realm import, the domain join in `workstation.py`, the Guacamole connection change, and new `scripts/verify.sh` checks (a Keycloak user exists in the directory, a disabled user cannot sign in to the desktop, another employee cannot sign in to a workstation).

## 6. Zero Trust architecture

### 6.1 NIST SP 800-207 tenets applied

| Tenet (Rose et al., 2020) | How it is applied here |
|---|---|
| All data sources and services are resources | Portal, API, Keycloak, desktops, database, cluster API: each has its own access check |
| All communication is secured regardless of network location | HTTPS to CloudFront, TLS to RDS (`sslmode=require`), RDP only inside the VPN, SSM over HTTPS; the design does not treat the VPN as "trusted" |
| Access is granted per session | Short-lived OIDC tokens (5 min); Guacamole sessions are per login; SSM sessions are logged |
| Access is decided by dynamic policy (identity + device state) | Keycloak roles **and** device posture: a workstation is reachable only after its baseline succeeded (P3-02) |
| Integrity and security posture of assets are monitored | SSM compliance per node; State Manager re-applies the baseline every 30 minutes and removes apps not allowed for the role |
| Authentication and authorisation are strict and enforced before access | No anonymous endpoints except the login page; RBAC in the portal and in Kubernetes; MFA for admins |
| Collect as much information as possible to improve security | Workflow history, `audit_log` table, CloudTrail, VPC flow logs, k3s audit log, Fluent Bit → CloudWatch |

### 6.2 The device-posture gate (onboarding)

A new workstation starts in **quarantine**: fw01 lets it reach only Systems Manager and the package mirrors, and the VM's own nftables is a second layer. The workflow waits until the baseline association has succeeded on that node. Then it lifts the quarantine on fw01, and after that step it creates the Guacamole connection. The same mechanism can put a workstation that falls out of compliance back in quarantine.

### 6.3 Micro-segmentation and least privilege per layer

| Layer | Control | Default |
|---|---|---|
| Edge | CloudFront only; ALB accepts only CloudFront's prefix list | Deny |
| VPC | Security groups referencing groups (`db` ← `nodes`), private subnets, data subnets without internet route | Deny inbound |
| Kubernetes | NetworkPolicy per namespace: default deny, explicit allows | Deny |
| Office | fw01 nftables (default drop between segments, quarantine set); workstations cannot reach each other | Deny |
| Identity | Roles per task; no shared accounts; MFA for admins | No access |
| Workloads | Pod Security `restricted`, non-root, read-only file system, no service-account token unless needed; IMDS hop limit 1 | Least privilege |

## 7. Data design and GDPR

### 7.1 Employee data (P3-04)

Table `employees` in database `hr` (`db/schema.sql`): `id`, `name`, `email`, `department`, `status`, `role`, plus `created_at` and `updated_at`. CHECK constraints restrict `status` and `role` (`onboarding`, `active`, `failed`, `offboarding`, `offboarded`; `hr`, `developer`, `finance`, `it-admin`). Table `audit_log` records actor, action, employee and details for every lifecycle step; the table is append-only.

**Persistence after a redeploy:** the database lives in its own Terraform root (`terraform/data`) with deletion protection and a final snapshot; `scripts/destroy.sh` only destroys the cluster root. A Kubernetes Job applies the schema at every deploy, and the schema is idempotent (`CREATE TABLE IF NOT EXISTS`). The test: insert a test employee, destroy and redeploy the cluster, read the same row with the same `id` and `created_at`.

### 7.2 GDPR

| Principle | Measure |
|---|---|
| Data minimisation | Only the six fields the case asks for; no private address, birth date or BSN |
| Purpose limitation | I use the data only for account and workstation provisioning |
| Storage limitation | A scheduled job anonymises offboarded records after a retention period of 30 days (Terraform variable `retention_days` in `terraform/lifecycle/variables.tf`, default 30) |
| Integrity and confidentiality | Encryption at rest (RDS, EBS, S3) and in transit (TLS); password in Secrets Manager, rotated by RDS; access through RBAC |
| Accountability | Audit log, workflow history, CloudTrail |
| Data location | EU only (eu-central-1 and the Fontys netlab in the Netherlands) |
| Logs | Fluent Bit masks e-mail addresses before logs leave the cluster; test data only (invented persons) |

## 8. Lifecycle flows

**Onboarding** (P3-01, P3-02, P3-03, P3-10): HR (role `hr-admin`) submits the form → the API writes the employee (`onboarding`) and an audit row → the poller starts the **onboard** state machine → Lambda creates the Keycloak user in the group of the role, with "set password + TOTP" required → SSM Run Command on the netlab management VM runs `workstation.py`, which clones `ws-<id>` from the Windows 10 or Ubuntu Desktop template, creates its computer account in `dc01`, joins it to the domain and registers it with SSM with tag `Role=<role>` → the VM boots in quarantine; State Manager applies the baseline and the role's applications → the workflow waits for compliance, lifts the quarantine on fw01, creates the Guacamole connection for that user only → `status=active`, audit row, e-mail to HR (SNS). Any failure → `status=failed`, alert, and the execution graph shows the failed step.

**Offboarding:** disable the Keycloak user and end their sessions; Keycloak writes the disabled account to `dc01`, so the desktop sign-in stops too → end active Guacamole sessions and remove the connection → save the employee's work files on srv01 → snapshot, power off and archive the VM, and delete its computer account in `dc01` → `status=offboarded`, audit row → anonymisation after the retention period.

**Work files after offboarding:** the company keeps what an employee made after they leave, but not on a desktop that nobody uses. mgmt01 packs the home folder inside the VM with the employee's own account (VMware Tools, no network path), encrypts it with `age` for the archive key and hands it to srv01 over a write-only `rrsync` account. srv01 keeps each archive read-only and immutable for 90 days, with its SHA-256; the workflow writes the name and hash into the audit log and the mail. Only an admin can read the decryption key in Secrets Manager (`scripts/archive-files.sh restore`). The powered-off VM stays for 3 days as a safety net, then a daily timer on mgmt01 deletes it. I chose an archive at offboarding over live home folders on a file server: the snap applications (Thunderbird, VS Code) break on an NFS home, NFS without Kerberos sends files unencrypted, and one file server would become a single point of failure for every login. A second copy outside the office (S3) is future work.

## 9. Monitoring, logging and cost

| Need | Design |
|---|---|
| Logs (P3-05) | Fluent Bit DaemonSet: container logs (CRI parser), app JSON, Kubernetes metadata, e-mail masking, k3s audit log, node journal → CloudWatch Logs; CloudTrail; VPC flow logs; retention per log group |
| Health and performance (P3-11) | kube-prometheus-stack: node and pod metrics, portal request rate, errors and latency, onboardings per day, time to provision; Alertmanager and CloudWatch alarms → SNS e-mail |
| Cost (P3-11, P3-12) | Cost-allocation tags (`Project`, `Case`, `ManagedBy` on every resource), AWS Budget with alerts at 50/80/100 %, Cost Explorer reports, a per-namespace estimate; `destroy.sh` removes the cluster and NAT gateway and stops the database after every session |
| Licensing (P3-08) | Separate chapter: pay-per-use of EC2, RDS, NAT, CloudWatch, SSM (hybrid nodes: $0.05 per session, $0.002 per Run Command since 30 Sep 2026); open-source licences (k3s, Keycloak, Guacamole, Prometheus: Apache 2.0); Ubuntu vs Ubuntu Pro; vSphere subscription; Microsoft 365 + Intune as the commercial alternative |

## 10. Initial IaC (Phase 1 deliverable)

| Path | What it builds | Lifetime |
|---|---|---|
| `terraform/network/` | VPC 10.50.0.0/16, 6 subnets in 2 zones, internet gateway, route tables, security groups `nodes` and `db`, emptied default security group | Persistent |
| `terraform/data/` | DB subnet group and RDS PostgreSQL 18.6 (gp2, encrypted, private, password managed in Secrets Manager, 7-day backups, deletion protection) | Persistent; stopped between sessions by `destroy.sh` |
| `terraform/platform/` | NAT gateway, node IAM role (SSM managed policy + read of the join token), join token in Parameter Store, k3s server + 2 agents with one install script (`node.sh.tftpl`) | Per working session |
| `k8s/namespaces.yaml`, `k8s/default-policies.yaml` | `hr-portal` and `hr-test` with Pod Security "restricted"; default-deny and DNS policies, applied to every namespace except the k3s system ones | Applied at deploy |
| `db/schema.sql`, `k8s/db-migrate.yaml` | Employee and audit tables, applied by a Job with the database secret | Applied at deploy |
| `scripts/deploy.sh`, `destroy.sh`, `kubeconfig.sh`, `psql.sh`, `verify.sh` | Session up (starts the database), session down (stops it; fails if anything is left running), API tunnel, one SQL statement, PASS/FAIL checks including micro-segmentation | n/a |

Terraform keeps its state in the existing S3 bucket with locking (`cs3/<root>.tfstate`). I read every plan before I apply it. Before the first apply, I used Codex for one independent code review. I fixed all six issues it flagged (approval prompt blocked by `-input=false`, join token in user data, kubeconfig in Run Command output, node-count check, tunnel handling, default-deny coverage).

## 11. Known gaps and risks

| Gap / risk | Mitigation |
|---|---|
| Self-managed control plane (single server) | Running workloads keep running while the server restarts. The cluster state (k3s datastore on the server) has no backup, so *replacing* the server means a fresh cluster: `scripts/deploy.sh` rebuilds everything that exists now from code, and the data is in RDS. Datastore backup or three servers is the fix if the cluster ever holds state that is not in code |
| CloudFront → ALB over HTTP | Restricted to CloudFront's prefix list; HTTPS once a domain exists |
| k3s join token and admin kubeconfig are credentials | Token in SSM Parameter Store (SecureString), read at boot by the node role, kept in a root-only file; never in user data. The token is also in the encrypted Terraform state. The node role can read every parameter in the account through the SSM managed policy: replace it with a scoped policy (Phase 2). The kubeconfig travels over a Session Manager channel instead of Run Command, so no copy stays in the SSM command history; it exists on the server and in the administrator's `~/.kube` (mode 600) |
| `kube-system` is not isolated by NetworkPolicy | It holds only the k3s add-ons (CoreDNS, Traefik, metrics); isolating it needs explicit allows for each, planned with the micro-segmentation work in Phase 4 |
| A new pod is unfiltered for about a second after it starts, until kube-router installs its rules (the segmentation test found this on 18 Nov) | The AWS layer still applies (database SG accepts only the nodes, data subnets have no internet route); workloads must not trust the network in that window. To evaluate in Phase 4: a CNI that applies policy before the pod starts (Calico or Cilium) |
| Before the fix, `deploy.sh` copied the RDS master password into `db-credentials` only at deploy time. RDS rotates the password every 7 days, so `psql.sh` could read a stale copy | Resolved (defect D-12, 30 Nov): the portal and the lifecycle Lambdas sign in as the restricted role `hr_app`. The master login is in the cluster only while the schema Job, the role Job or `scripts/psql.sh` runs (`scripts/db-master.sh` reads the current value from Secrets Manager each time and deletes the Secret after), so a rotation needs no refresh |
| One domain controller (`dc01`) | Workstations sign in with cached credentials while `dc01` is down, but a new employee or a changed password waits for it. A second controller in the netlab removes that risk; nightly Samba backups to srv01 cover a lost VM |
| The desktop asks for the password once more | RDP cannot take a Keycloak token. The employee types the same password, and Guacamole no longer stores one. Single sign-on without that prompt needs a smart-card or certificate sign-in, which is out of scope |
| Keycloak and the directory can drift if someone edits the directory by hand | Only Keycloak writes accounts; IT admins get no write rights on `Employees`. A nightly Keycloak sync shows differences |
| One NAT gateway | If zone a fails, the portal stays up but loses internet access for updates. One NAT gateway per zone doubles the monthly gateway cost |

## 12. References

Amazon Web Services. (n.d.). *Managing passwords with Amazon RDS and AWS Secrets Manager*. Amazon RDS User Guide. Retrieved 18 November 2026, from https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-secrets-manager.html

Fontys ICT. (2026). *Case Study 3: Core assignments, requirements and platform options* [Canvas course pages, course 15952]. Fontys University of Applied Sciences.

K3s Project. (n.d.). *K3s documentation: Architecture and networking*. Retrieved 18 November 2026, from https://docs.k3s.io/

Kubernetes Authors. (n.d.). *Network policies*. Kubernetes Documentation. Retrieved 18 November 2026, from https://kubernetes.io/docs/concepts/services-networking/network-policies/

Rose, S., Borchert, O., Mitchell, S., & Connelly, S. (2020). *Zero trust architecture* (NIST Special Publication 800-207). National Institute of Standards and Technology. https://doi.org/10.6028/NIST.SP.800-207
