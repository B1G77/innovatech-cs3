---
title: "Innovatech Case Study 3: Security implementation report"
subtitle: "Endpoint security and micro-segmentation as built and tested, with the security configuration guide (REQ-NCA-P3-02, P3-03, P3-06, P3-07, P3-09, P3-10)"
author: Gonçalo Garcia Queiroz Barradas
date: 30 November 2026
---

I used AI to complement my work on this document, within the amber zone of the Fontys AI policy. I reviewed all of its output myself, and the AI usage log in docs/ai-usage-log.md records each session.

Every result below comes from a test run in the session of 29 and 30 November; the evidence files sit in `docs/evidence/2026-11-29-session/`. The Architecture Design (§3, §5, §6) holds the design reasoning. This report describes what runs and what the tests showed.

## 1. Summary

| Requirement | What protects it | Test | Result |
|---|---|---|---|
| P3-02 Baseline before access | New workstations start in quarantine on fw01; the onboarding workflow releases them only after every baseline association reports Success | T-LC-03, T-SEC-04 | pass; T-SEC-04 partly (see §3.6) |
| P3-03 Application policy | Ansible installs the packages of the employee's role and removes those of the other roles, every 30 minutes | T-LC-04, T-LC-05 | pass; T-LC-04 partly, at command level (see §3.6) |
| P3-06 Micro-segmentation | Four layers: edge, AWS security groups, Kubernetes NetworkPolicies, office firewall plus host firewall on each workstation | T-PLAT-02, T-SEC-01..06 | pass; T-SEC-04 partly (see §3.6) |
| P3-07 Least-privilege firewall rules | Default deny on every layer; each allowed path names its source, destination and port | T-SEC-03, T-SEC-05, T-SEC-06 | pass |
| P3-09 RBAC for the cloud platform | IAM roles per job behind SSO; Kubernetes RBAC per role | T-PLAT-06, T-SEC-08 | pass |
| P3-10 RBAC for the portal and desktops | Keycloak groups and roles, MFA for every account, one desktop connection per employee | T-PLAT-05, T-SEC-07, T-LC-06 | pass |

I found nine security defects in testing and fixed and retested all nine (§7). §8 lists seven further risks: I fixed two of them on 30 November and accept the other five, each with future work.

## 2. Threats this design answers

| Threat | Main controls | Section |
|---|---|---|
| A stolen employee password | TOTP for every account, brute-force lockout, 5-minute access tokens | §5 |
| A new or unmanaged device reaches company systems | Quarantine on fw01 until the baseline succeeds | §3.1 |
| A compromised workstation attacks its neighbours | Host firewall on each workstation; peers never pass fw01, so the host itself refuses them | §4.2 |
| A compromised pod moves through the cluster | Default-deny NetworkPolicies, Pod Security, no service-account tokens | §4.4 |
| An internet attacker skips the edge | The ALB admits only CloudFront and requires a secret origin header | §4.5 |
| A leaver keeps access | Offboarding removes every access path within 80 seconds (requirement: 5 minutes) | §3.5 |

## 3. Endpoint security

The endpoints are Ubuntu Desktop 24.04 virtual machines in the Fontys Netlab vSphere cluster, one per employee. `mgmt01` clones them from a template; Systems Manager (SSM) State Manager configures them with the Ansible roles `common` and `workstation`.

### 3.1 Enrolment and the device-posture gate

1. The onboarding workflow (Step Functions) asks `mgmt01` to clone `ws-<id>` with the fixed address `10.10.10.(100+id)`.
2. `mgmt01` registers the VM in SSM with the tags `Role=workstation` and `AppRole=<role>`. The matching association `innovatech-cs3-ansible-ws-<role>` runs the baseline at once and every 30 minutes after.
3. fw01 keeps the VM in **quarantine**: its address is not in the nftables set `cleared`, so it reaches only DNS on fw01 and HTTP/HTTPS on the internet (SSM and the package mirrors). The cluster cannot reach it.
4. `CheckBaseline` waits until every association of that node reports Success. A failed or missing run keeps the VM in quarantine (defect D-02 fixed this gate).
5. `ReleaseQuarantine` runs `quarantine.sh release <ip>` on fw01. Only then does `CreateDesktopAccess` create the Guacamole connection.

T-LC-03 showed the gate working: ws-15 and ws-16 stayed in quarantine while their first baseline failed (D-15, D-17), and `cleared` stayed empty until each first release.

### 3.2 Baseline configuration

| Control | Setting | Source |
|---|---|---|
| Updates | All updates at each run; `unattended-upgrades` daily; reboot one minute after a run that needs it | `ansible/roles/common`, `workstation` |
| Host firewall | nftables, policy drop; new connections only RDP from the cluster app subnets `10.50.10.0/23` | `workstation/templates/nftables.conf.j2` |
| No SSH | `openssh-server` purged; no port 22 rule. IT manages workstations through SSM only (D-20) | `common/tasks/main.yml` |
| Remote desktop | xrdp with `security_layer=tls` | `workstation/tasks/main.yml` |
| Audit and confinement | `auditd` and AppArmor installed and running | same |
| Logins | No automatic or timed login in GDM; the template account `student` is locked once the employee account exists | same |
| Screen lock | Off, with locked dconf keys: the employee never knows the local password, because Guacamole signs in to RDP for them. The Keycloak login with MFA and the Guacamole session protect the desktop (D-23) | same |
| Privileges | Only `it-admin` employees are in `sudo` (with a password); only developers are in `docker` | same |
| Compliance record | `/etc/innovatech/compliance` holds `app_role`, `baseline=ok` and the time of the run | same |
| Agent health | A systemd timer restarts the SSM agent if it hibernated while the network was down | `common/tasks/main.yml` |

Servers (fw01, mgmt01, srv01) keep SSH with keys only, no root login and three attempts per connection.

### 3.3 Application policy per role

| Role | Installed | Removed when present |
|---|---|---|
| hr | LibreOffice Writer, Thunderbird (snap) | the packages of the other three roles |
| developer | git, docker.io, VS Code (snap) | same rule |
| finance | LibreOffice Calc, GnuCash | same rule |
| it-admin | htop, nmap, Remmina, tcpdump | same rule |

In T-LC-05 I installed `htop` and the `thunderbird` snap on a finance VM by hand. The next finance run removed both and kept Calc and GnuCash. The 30-minute schedule bounds how long a forbidden application can stay.

### 3.4 Access to the desktop

Employees never connect to a workstation directly. They open `/desktop` through CloudFront, sign in to Guacamole with Keycloak (password and TOTP), and Guacamole shows one connection: their own. `guacd` in the cluster opens RDP over the site-to-site VPN. In T-LC-06 a direct link to another employee's connection id opened no session, and T-SEC-05 showed that RDP works only from the cluster subnets.

### 3.5 Offboarding the device

The offboarding workflow disables the Keycloak user and ends its sessions, removes the Guacamole user and connection, runs `quarantine.sh block <ip>` on fw01, deregisters the node from SSM, deletes the workstation login secret and the first-login password, and takes snapshot `offboarded-YYYYMMDD` before it powers off and renames the VM `ws-<id>-archived-YYYYMMDD`. In T-LC-08 the portal session and the old API token got 403 at once, a desktop reconnect failed at 20 seconds, and the last access path closed after 80 seconds. After 30 days a scheduled job anonymises the employee row (T-LC-13).

Before the VM goes, the workflow saves the employee's work files (T-LC-15). mgmt01 packs the home folder with the employee's own login through VMware Tools and streams it from the VM straight into `age`, so only the encrypted file ever lands on mgmt01's disk; the private key sits in Secrets Manager, and no office node may read it. An unreadable file stops the step, so an incomplete archive never replaces the VM. srv01 receives the archive through account `archive`, whose key works only from mgmt01 and only for `rrsync -wo -no-del -munge` into a drop folder. A systemd path unit moves each archive through a root-only staging folder into the store, refuses links and odd names, records its SHA-256 and sets the immutable flag; a daily timer deletes archives after 90 days. I attacked the store on 30 November: mgmt01 could not read an archive back, open a shell or delete in the drop folder; a forged upload with an existing name was rejected; root on srv01 got "Operation not permitted" on delete; ws-32 could not reach srv01 on port 22. A restored archive returned a test document with the same SHA-256 it had on the desktop. Codex then reviewed the feature; I fixed its findings on symbolic links (the wizard marker in the employee's home, the store script), plaintext on mgmt01 and silent partial archives, and retested (T-LC-15).

### 3.6 Evidence and open points

Evidence: `T-LC-02-real-onboarding.txt`, `T-LC-04-05-applications.txt`, `T-LC-06-own-desktop.txt`, `T-LC-08-09-offboarding.txt`, `T-SEC-04-05-quarantine-firewall.txt`, `T-SEC-05-retest-D-20.txt`.

- T-SEC-04 is partly passed. After `block`, fw01 drops all traffic between the cluster and the VM (D-21) and a reconnect fails, but the open Guacamole page froze. I saw no disconnect message within 120 seconds while Guacamole waited for the TCP connection to time out.
- T-LC-04 is partly passed. Every role application answers at command level, but I did not check the GUI start of each application one by one. In the final demo I start each application by hand to check the GUI start.
- Disk encryption inside the workstation VMs is not part of the baseline. I accept this risk: the VMs are test machines with invented data only, and the Netlab datastore is outside my control. In production I would use LUKS or vSphere VM encryption (§8).

## 4. Micro-segmentation

### 4.1 Layers

```
internet ──HTTPS──> CloudFront ──HTTP + secret header──> ALB ──80──> Traefik ──> pod (NetworkPolicy)
                                                                               │
                         RDS (security group: nodes and Lambdas only) <──5432──┘
cluster app subnets ──VPN (IPsec)──> fw01 ──3389, cleared VMs only──> workstation (host firewall)
```

Every layer denies by default. A request has to pass each layer on its path, so a mistake in one layer does not open a path on its own. For example, fw01 lets cleared workstations send traffic to the cloud range, but the node security group admits nothing from the office, so a workstation still cannot reach a pod.

### 4.2 Office: fw01 and the workstation host firewall

fw01 (nftables, `ansible/roles/office_firewall/templates/nftables.conf.j2`) separates four zones: WAN, workstations `10.10.10.0/24`, servers and management `10.10.20.0/24`, and the VPN tunnels to the cloud.

| From → to | Allowed | Everything else |
|---|---|---|
| Quarantined workstation → internet | TCP 80 and 443, no private ranges | drop and log `FW-DROP quarantine` |
| Cluster → workstation | TCP 3389 from the app subnets to `cleared` addresses only | drop and log `FW-DROP cloud-to-office` |
| Cluster ↔ blocked workstation | nothing, also on open connections (two rules before the established rule, D-21) | |
| Workstation → servers | DNS, HTTP and HTTPS (TCP 22 removed on 30 November, §8) | drop and log `FW-DROP internal` |
| mgmt01 → vCenter and ESXi | HTTPS only | |
| Office → internet | public addresses only, never other Netlab networks | |
| → fw01 itself | DNS from the office and the cloud; IKE from the WAN; BGP only over the tunnels; SSH only from the lab VPN and the management VLAN (D-04) | drop and log `FW-DROP input` |

Workstations on the same VLAN reach each other without fw01, so each workstation refuses them itself (§3.2). In T-SEC-05 a peer (ws-15) and mgmt01 got no connection to ws-19 on port 22 or 3389.

### 4.3 Cloud network: subnets and security groups

| Subnet tier | Internet route | Holds |
|---|---|---|
| public `10.50.0.0/24`, `10.50.1.0/24` | internet gateway | ALB, NAT gateway |
| app `10.50.10.0/23` | NAT gateway, only while a cluster exists | k3s nodes, lifecycle Lambdas |
| data `10.50.20.0/23` | none | RDS PostgreSQL |

| Security group | Inbound | Outbound |
|---|---|---|
| `innovatech-cs3-alb` | TCP 80 from CloudFront's origin-facing prefix list | TCP 80 to the nodes group |
| `innovatech-cs3-nodes` | all from the nodes group; TCP 80 from the ALB and the Lambda groups | all (through the NAT gateway) |
| `innovatech-cs3-db` | TCP 5432 from the nodes and the Lambda groups | none |
| `innovatech-cs3-lambda` | none | TCP 80 to the nodes, 5432 to the database, 443 to AWS APIs |
| default group | emptied, so nothing uses it by accident | |

Every rule between AWS resources references a security group, not an address range. No group admits `0.0.0.0/0` or `::/0` (T-SEC-01). Nodes have no public address and no SSH key; administrators use Session Manager.

### 4.4 Kubernetes: NetworkPolicies and workload hardening

`k8s/default-policies.yaml` puts `default-deny` (ingress and egress) and `allow-dns` into every namespace except the k3s system ones. Each other path has its own policy next to the workload:

| Namespace | Allowed in | Allowed out |
|---|---|---|
| `hr-portal` | Traefik on 8000; Prometheus on 9100 | Keycloak 8080; the data subnets on 5432 (pods labelled `db-access=true` only) |
| `hr-test` | Traefik on 8000; Prometheus on 9100 | Keycloak 8080; **no database** |
| `identity` | Traefik, the portals, Grafana and Guacamole on 8080; Prometheus on 9000; the other Keycloak pod on 7800 and 57800 | the data subnets on 5432; the other Keycloak pod |
| `desktop` | Traefik to Guacamole on 8080; Guacamole to guacd on 4822 | guacd: RDP to `10.10.10.0/24:3389` only; Guacamole: guacd, Keycloak, database |
| `observability` | Traefik to Grafana on 3000 | Prometheus: the scrape ports listed per target; Grafana: Keycloak |

The paired database probe in `scripts/verify.sh` proves the split on every run: the same pod spec reaches RDS from `hr-portal` and gets no answer from `hr-test` (T-PLAT-02, T-SEC-02).

Workload hardening:

- Pod Security admission `restricted` in `hr-portal` and `hr-test`; `baseline` (with a `restricted` warning) in `identity` and `desktop`; `privileged` in `observability`, because Fluent Bit and node-exporter read the host.
- Containers run as non-root with a read-only root file system, all capabilities dropped and no service-account token unless they need one.
- IMDSv2 has a hop limit of 1, so pods on the pod network cannot use the node's IAM role. Fluent Bit uses it through the host network. k3s encrypts Secrets at rest (`--secrets-encryption`) and writes an API audit log.

### 4.5 Edge

CloudFront serves HTTPS and redirects HTTP. The ALB forwards only requests that carry the secret header `X-Origin-Verify`; others get 403. Listener rules answer 403 for `/auth/admin*`, `/auth/realms/master*`, `/metrics*` and `/test/metrics*` (T-SEC-06, after D-06 and D-11).

## 5. Identity and access

| Who | Identity | Control |
|---|---|---|
| Employees (portal, desktop, Grafana) | Keycloak realm `innovatech`, groups `hr`, `developer`, `finance`, `it-admin` | Password of at least 12 characters, TOTP required at first login, lockout after repeated failures, access tokens of 5 minutes, idle session 30 minutes |
| Platform administrators | AWS SSO with Fontys MFA, then IAM role `platform-admin`, `developer` or `read-only` (1-hour sessions, no access keys) | Kubernetes RBAC: IT administers the cluster; the developer reads portal pods but no Secrets; the auditor reads nodes but no Secrets |
| CI pipeline | GitHub OIDC role, no stored key | Push to ECR only |
| Portal and Lambdas → database | Role `hr_app`: SELECT, INSERT, UPDATE; no DELETE, so `audit_log` stays append-only | The schema Job, the role Job and `scripts/psql.sh` use a short-lived copy of the RDS master login (D-12) |

The portal checks the role on every API call. The automated matrix in `scripts/verify.d/30-accounts.sh` checks 29 verdicts for the four test accounts and an anonymous caller on every run (T-PLAT-05). T-SEC-07 showed that a password alone or a wrong code gives no token.

Secrets live in AWS Secrets Manager. Deploy scripts pipe them into Kubernetes Secrets without writing them to disk. `verify.sh` searches the code for password values on every run.

## 6. Monitoring and audit trail

- Portal `audit_log` table: every onboarding and offboarding request with its actor (append-only for `hr_app`).
- Step Functions history of every lifecycle workflow.
- CloudWatch Logs: container logs with e-mail addresses masked by Fluent Bit (30 days), k3s API audit log (90 days), VPC flow logs (14 days), Lambda logs (14 days).
- CloudTrail through the Fontys organisation trail.
- fw01 and workstation drops log with the prefixes `FW-DROP` and `WS-DROP` in the host journal. They do not reach CloudWatch; I accept this risk (§8).
- Alerts by e-mail through SNS to a confirmed subscriber: CloudWatch alarms, budget notices and the lifecycle notices (T-LC-12, T-MON-04).

## 7. Security defects found and fixed during testing

| Defect | Found by | Problem | Fix | Retest |
|---|---|---|---|---|
| D-02 | Code audit | The baseline gate accepted any successful association | Gate requires Success on every association of the node | pass |
| D-04 | Code audit | fw01 accepted SSH from any source | SSH only from the lab VPN and the management VLAN | pass (T-SEC-03) |
| D-05 | Code audit | The portal access log kept OIDC callback query strings | Query strings dropped from the log | pass: 35 callbacks in 24 hours, none with a query string |
| D-06 | Code audit | The ALB deny rule had four path values; the limit is three | Rule split | pass (T-SEC-06) |
| D-11 | T-SEC-06 | `/grafana/metrics` reachable from the internet | ALB rule 11 | pass |
| D-12 | T-PORT-03 | A long-lived copy of the RDS master password stayed in the cluster and went stale after rotation | Short-lived Secret per use (`scripts/db-master.sh`) | pass (`verify-run5.txt`) |
| D-15 | T-LC-03 | The baseline failed on a template without an SSH server | Superseded by D-20 | pass |
| D-20 | T-SEC-05 | Workstations ran an SSH server for a path that did not exist | SSH removed from workstations | pass |
| D-21 | T-SEC-04 | `quarantine.sh block` did not cut an open desktop session | Drop rules before the established rule | pass |

Two availability defects also touch security, because a failing identity provider blocks every login: D-10 (one Keycloak replica) and D-22 (one Traefik replica). Both now run two replicas over two zones; a node drain caused no failed request (T-FAIL-02).

## 8. Remaining risks, decisions and future work

| Risk | Impact | Decision | Future work |
|---|---|---|---|
| CloudFront → ALB runs over HTTP | Traffic between the edge and the ALB is not encrypted inside AWS | Accepted | HTTPS on the ALB once Innovatech has a domain |
| `kube-system` has no NetworkPolicy | A compromised add-on (Traefik, CoreDNS) is not contained by policy | Accepted | Policies for Traefik and CoreDNS first |
| A new pod is unfiltered for about one second | kube-router installs a pod's rules shortly after it starts | Accepted | A CNI that applies policy before the pod starts (Cilium or Calico) |
| No disk encryption inside the workstation VMs | The workstation disks depend on the Netlab datastore, which is outside my control | Accepted: test machines with invented data only (§3.6) | LUKS or vSphere VM encryption in production |
| fw01 and workstation drop logs (`FW-DROP`, `WS-DROP`) stay in the host journal | The drops are missing from the central logs in CloudWatch (§6) | Accepted | Ship them to CloudWatch with the CloudWatch agent or Fluent Bit on the hosts |
| Cleared workstations could open SSH to the servers before the fix | A compromised workstation could try SSH logins on mgmt01 and srv01 (keys only) | Fixed on 30 November. I removed TCP 22 from the fw01 rule "workstations → servers" (`ansible/roles/office_firewall/templates/nftables.conf.j2`); workstations reach the servers on DNS, HTTP and HTTPS only. Evidence: `docs/evidence/2026-11-29-session/security-fixes-2026-11-30.txt` | None |
| The Keycloak client `verify` allows password + TOTP sign-in without a browser | Used by the test scripts; it gives attackers a scriptable login (lockout and TOTP still apply) | Fixed on 30 November. The client is off outside test sessions: the realm file sets it disabled, `scripts/verify-client.sh` (`on`, `off`, `status`) switches it, and `scripts/verify.d/30-accounts.sh` switches it on only for the account checks and off again. A new `verify.sh` check fails when it stays on. Evidence: `docs/evidence/2026-11-29-session/security-fixes-2026-11-30.txt` | None |

## 9. Security configuration guide

Every rule lives in Git. Change it there, never on the host: State Manager and the deploy scripts overwrite local edits.

| To change | Edit | Apply | Check |
|---|---|---|---|
| fw01 zones and quarantine rules | `ansible/roles/office_firewall/templates/nftables.conf.j2` | `terraform -chdir=terraform/office apply` (new bundle; associations run again) | `quarantine.sh list` on fw01; T-SEC-03, T-SEC-04 |
| Workstation baseline or host firewall | `ansible/roles/common`, `ansible/roles/workstation` | same apply | association status Success; T-SEC-05 |
| Applications per role | `ansible/roles/workstation/defaults/main.yml` (`role_apt`, `role_snap`) | same apply | T-LC-05 |
| Security groups and subnets | `terraform/network/main.tf`, `access.tf` | `terraform -chdir=terraform/network apply`, after reading the plan | `scripts/verify.sh` |
| Edge rules | `terraform/platform/alb.tf`, `terraform/ops` | `scripts/deploy.sh` | T-SEC-06 |
| NetworkPolicies | `k8s/default-policies.yaml`, `k8s/<part>/network-policies.yaml` | the deploy hook of that part (`scripts/deploy.d/`) | `scripts/verify.sh` (database probes) |
| Roles, MFA and password policy | `k8s/identity/realm-innovatech.json` (first start); the Keycloak admin console after that | `scripts/deploy.d/20-identity.sh` | T-SEC-07, account matrix |
| Test client `verify` (off outside test sessions) | nothing; the realm file sets it disabled | `scripts/verify-client.sh on` or `off` | `scripts/verify-client.sh status`; `scripts/verify.sh` |
| Cloud roles | `terraform/iam`, `k8s/rbac/rbac.yaml` | Terraform apply; `kubectl apply` | T-SEC-08 |

Manual actions for incidents (details in `docs/runbooks.md`):

- Isolate a workstation: on fw01, `sudo /opt/innovatech/quarantine.sh block <ip>`. This cuts open desktop sessions too. `release <ip>` undoes it.
- Lock an employee out at once: run the offboarding from the portal, or disable the user in Keycloak (R7).
- Rotate a secret: runbook R10.

## 10. References

- Rose, S., Borchert, O., Mitchell, S., & Connelly, S. (2020). *Zero Trust Architecture* (NIST SP 800-207). National Institute of Standards and Technology.
- Kubernetes documentation: Network Policies; Pod Security Standards.
- Innovatech Case Study 3: Architecture Design (§3, §5, §6, §11), Test plan and results, Runbooks.
