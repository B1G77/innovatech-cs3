---
title: LO2 Enhanced Securing: Evidence
subtitle: Innovatech Case Study 3 · Zero Trust and least privilege for the employee lifecycle, with MFA, a device-posture gate, fast offboarding and GDPR, tested on the live platform
author: Gonçalo Garcia Queiroz Barradas (SN 5299543)
date: 2 December 2026
footer: Gonçalo Barradas
code_font: Arial
---

# About this evidence

**Purpose.** This document shows how I secured the employee lifecycle of Innovatech: every account signs in with MFA, every request is checked against a role, a new workstation stays in quarantine until its baseline passes, and a leaver loses all access within minutes. It also shows how I handle employee data under the GDPR. I tested each control on the live platform and fixed the defects the tests found.

**Learning outcome.** *After conducting methodical research, you are able to analyze the requirements, provide advice, create a design, and implement modern and traditional advanced security measures including measures to increase business continuity, across all infrastructure domains based on the analyzed requirements of a large SME.*

**How it was produced.** I derived the security requirements from the case, applied the NIST Zero Trust tenets to each layer, built every control as code (Terraform, Ansible, Kubernetes manifests, the portal and the lifecycle Lambdas) and tested it with the test plan in `docs/test-plan.md`. The tests ran on 29 and 30 November 2026; the evidence files are in `docs/evidence/2026-11-29-session/`. They ran on the Ubuntu desktops of earlier test employees. The final demo uses four employees with ids 1 to 4: HR and Finance on Windows 10 desktops ws-1 and ws-3, Developer and IT Admin on Ubuntu desktops ws-2 and ws-4.

| ID | What it shows | Requirement | Result |
|---|---|---|---|
| T-SEC-07, T-PLAT-05 | MFA for every account; 29 role verdicts | P3-10, NFR-04 | Password alone gives no token; 29 of 29 verdicts match |
| T-PORT-02, T-PORT-03, T-LC-06 | Rights in the portal and on the desktops | P3-10, FR-14, NFR-01 | Forbidden pages 403; missing or wrong CSRF token 400; another desktop "does not exist" |
| T-SEC-01, 02, 03, 05, 06 | No public addresses; default deny on four layers | P3-06, P3-07, NFR-02, NFR-03 | pass |
| T-LC-03, T-SEC-04 | Quarantine on fw01 until the baseline passes | P3-02, FR-05 | T-LC-03 pass; T-SEC-04 partly pass |
| T-LC-08, T-LC-09 | Offboarding removes every access path | P3-01, NFR-12 | Last access gone after 80 s (target 5 minutes) |
| T-LC-13, T-MON-02, T-LC-15 | Anonymisation after 30 days; e-mail masked in logs; work files kept encrypted and immutable for 90 days | NFR-06, FR-13, FR-21 | pass; 6 archives, every attack on the store failed |

# 1. Research and analysis

My analysis found three security pain points in the old process (`docs/analysis-requirements.md`): rights are given by memory, not by role (PP3); offboarding is forgotten or incomplete, so accounts stay active after someone leaves, the main security risk of the case (PP5); and there is no audit trail (PP6). The core assignment asks for a solution that adheres to Zero Trust principles, and the requirements P3-02, P3-06, P3-07, P3-09 and P3-10 ask for baselined devices, micro-segmentation, least-privilege firewall rules and RBAC (Fontys ICT, 2026). I used NIST SP 800-207 as the frame: no trust based on network location, access per session, and a decision on identity and device state (Rose et al., 2020).

| Question | Options I compared | Choice | Why |
|---|---|---|---|
| Central identity | Local accounts per system, a directory server (FreeIPA or Active Directory), Keycloak, Microsoft Entra ID | Keycloak realm `innovatech` | One login for portal, desktop and Grafana; local accounts are the as-is problem; a directory adds a second identity system; Entra ID needs paid licences |
| Device posture | Access as soon as the VM is cloned, quarantine on fw01 | Quarantine until every baseline association reports Success | A new device reaches nothing of the company before it is hardened (P3-02) |
| Work files after offboarding | Live home folders on an NFS server, an encrypted archive at offboarding | Archive with `age` on srv01, 90 days | Snap applications break on NFS homes, NFS without Kerberos sends files in clear text, and one file server would be a single point of failure |

# 2. Advice and design

![The network design: CloudFront is the only way in, nodes and the database have private addresses only, and a new workstation stays in quarantine behind fw01](../diagrams/network-aws.png)

| Layer | Control | Default |
|---|---|---|
| Edge and VPC | CloudFront only; the ALB admits CloudFront's prefix list and requires the secret header `X-Origin-Verify`; security groups reference groups; data subnets have no internet route | Deny inbound |
| Kubernetes | `default-deny` NetworkPolicy in every namespace except the k3s system ones (Kubernetes Authors, n.d.-a); Pod Security `restricted` for the portal (Kubernetes Authors, n.d.-b) | Deny |
| Office | fw01 nftables: only addresses in the set `cleared` leave quarantine; a host firewall on each workstation | Drop |
| Identity | Keycloak groups `hr`, `developer`, `finance`, `it-admin`; TOTP for every account; access tokens of 5 minutes | No access |

**GDPR by design.** I applied the GDPR principles of data minimisation, storage limitation and EU data location (European Parliament & Council of the European Union, 2016). The `employees` table holds only the six fields the case asks for, plus two timestamps. The workloads and the database run in eu-central-1 and the desktops in the Fontys netlab; CloudFront may also serve users from North American edge locations (price class 100). Fluent Bit replaces the part before the `@` of every e-mail address before a log line leaves the cluster. A scheduled job anonymises offboarded records after 30 days (`retention_days` in `terraform/lifecycle/variables.tf`).

# 3. Realization and tests

## T-SEC-07 and T-PLAT-05: MFA and roles for every account

**What I did.** The realm file `k8s/identity/realm-innovatech.json` sets TOTP and a new password as required actions for every new user, a password of at least 12 characters and brute-force protection (Keycloak, n.d.). I tried to sign in as `test-hr` and `test-it` with the password alone, with a wrong code and with the right code. `scripts/verify.d/30-accounts.sh` checks 29 verdicts for the four role accounts and an anonymous caller on every run.

![TOTP enrolment at the first sign-in in Keycloak](img/keycloak-mfa.png)

**What it proves.** A stolen password alone gives no token: only password plus TOTP did. Two failures within one second locked the account for 60 seconds. HR was refused `/api/audit` and IT read it, and all 29 verdicts matched.

## T-PORT-02, T-PORT-03 and T-LC-06: rights checks in the portal and on the desktop

**What I did.** The portal works as a backend for the browser (BFF): it holds the tokens in one cookie that Fernet encrypts and authenticates, marked `HttpOnly`, `Secure` and `SameSite=Lax`. Forms carry a CSRF token, and the Content-Security-Policy allows resources from the portal only. The portal checks the role before it validates the input, and refuses an administrator who tries to offboard their own account (`app/portal/api.py`). I submitted the onboarding form without a CSRF token and with a wrong one, and opened another employee's desktop link from each role.

![T-LC-06: a direct link to another employee's desktop opens no session](../evidence/2026-11-29-session/T-LC-06-other-link.png)

**What it proves.** Both forged forms returned 400 and created nothing. Developer and Finance got 403 on the employee list and the onboarding form, and only IT read `/audit`. Guacamole answered "The requested connection does not exist" for another employee's desktop, also for IT.

## T-SEC-01, 02, 03, 05 and 06: no public addresses and default deny on every layer

**What I did.** I ran `scripts/verify.sh`, which checks addresses, security groups and the paired database probe. I tried SSH to fw01 from the lab VPN, the management VLAN and a workstation, and RDP and SSH to a workstation from a peer and from mgmt01. I requested the internal paths through CloudFront.

**What it proves.** Nodes and office hosts have private addresses only, RDS has `PubliclyAccessible=False` and no group admits `0.0.0.0/0`. The same probe reaches RDS from `hr-portal` and gets no answer from `hr-test`. fw01 accepted SSH from the lab VPN and the management VLAN and refused a workstation and a cluster node. A peer and mgmt01 got no connection to ws-19, and `/auth/admin/`, `/auth/realms/master/`, `/metrics` and `/test/metrics` returned 403.

## T-LC-03 and T-SEC-04: quarantine until the baseline passes

**What I did.** During real onboardings I watched `CheckBaseline`, the SSM association status and `quarantine.sh list` on fw01. Then I blocked a cleared workstation with an open desktop session.

**What it proves.** The gate held: ws-15 and ws-16 stayed in quarantine while their first baseline failed, and `cleared` stayed empty until each first release. After fix D-21, `block` stops all traffic between the cluster and the VM and a reconnect fails. T-SEC-04 passed in part: the open Guacamole page froze and showed no disconnect message within 120 seconds.

## T-LC-08 and T-LC-09: access ends within minutes

**What I did.** I kept the portal session, an API token and the desktop of employee 17 open, offboarded the employee as HR and checked the session and token every 5 seconds, the desktop every 20 seconds and a fresh login every 30 seconds. HR now confirms each offboarding on a separate page first.

![HR confirms the offboarding before it starts](img/offboard-confirm.png)

![T-LC-08: the open desktop disconnected 34 seconds after the request](../evidence/2026-11-29-session/T-LC-08-desktop-after.png)

**What it proves.** The portal session and the old API token got 403 at once, Keycloak disabled the user at 29 seconds and a fresh login failed at 80 seconds, well under the 5 minutes of NFR-12. The workflow removed the Guacamole connection, blocked the IP on fw01, deregistered the node and archived the VM with a snapshot.

## T-LC-13, T-MON-02 and T-LC-15: GDPR and the work-file archive

**What I did.** I backdated one offboarded row by 31 days and invoked the anonymisation job by hand. A probe pod logged an invented address. For the archive, I put a document with a known SHA-256 on a desktop, offboarded the employee, restored the archive and attacked the store on srv01.

**What it proves.** Only row 17 became `Anonymised` with `anonymised-17@invalid`, and its Keycloak user is gone; rows 7 and 8 kept their values. CloudWatch shows `***@innovatech.test` and no plain address. The archive is encrypted with `age` before it touches mgmt01's disk, and srv01 keeps it immutable for 90 days. Reading back, a shell and deleting with the upload key all failed, root got "Operation not permitted" and the restore returned the same SHA-256.

## Security defects found and fixed

**What I did.** I audited the code and ran the tests. Together they found nine security defects: D-02, D-04, D-05, D-06, D-11, D-12, D-15, D-20 and D-21 (`docs/security-implementation-report.md` §7). On 30 November I also removed TCP 22 from the fw01 rule "workstations to servers" and turned the Keycloak test client `verify` off outside test sessions.

**What it proves.** I fixed and retested all nine. Two examples: the baseline gate first accepted any successful association (D-02), and fw01 first accepted SSH from any source (D-04). Each fix has a retest in `docs/test-plan.md`.

# 4. What I learned

The tests found problems that reading the code did not. D-21 is the clearest one: the block rule looked right, but an open session survived it because the firewall accepts established traffic first. I now test a control against an open session as well as a new connection.

I also learned that least privilege includes removing paths nobody uses. The SSH server on the workstations served no real path, so I removed it. Each control I add needs a test that tries to break it, and each risk I keep needs a written decision in the security report.

# Sources

European Parliament & Council of the European Union. (2016). *Regulation (EU) 2016/679 (General Data Protection Regulation)*. Official Journal of the European Union, L 119, 1–88. https://eur-lex.europa.eu/eli/reg/2016/679/oj

Fontys ICT. (2026). *Case Study 3: Core assignments and requirements* [Canvas course pages, course 15952]. Fontys University of Applied Sciences.

Keycloak. (n.d.). *Server administration guide*. https://www.keycloak.org/docs/latest/server_admin/

Kubernetes Authors. (n.d.-a). *Network policies*. Kubernetes Documentation. https://kubernetes.io/docs/concepts/services-networking/network-policies/

Kubernetes Authors. (n.d.-b). *Pod Security Standards*. Kubernetes Documentation. https://kubernetes.io/docs/concepts/security/pod-security-standards/

Rose, S., Borchert, O., Mitchell, S., & Connelly, S. (2020). *Zero trust architecture* (NIST Special Publication 800-207). National Institute of Standards and Technology. https://doi.org/10.6028/NIST.SP.800-207
