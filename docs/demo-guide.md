---
title: Innovatech Case Study 3: Demo guide
subtitle: The steps, the pages to open and where each requirement shows
author: Gonçalo Garcia Queiroz Barradas
date: 2 December 2026
---

The platform runs day and night, so I only sign in and show. This guide holds no secrets: `scripts/demo-login.sh` copies each one to the clipboard. Base address: `https://d3opkld0ql7lp7.cloudfront.net`.

## 1. Before the demo (5 minutes)

1. `aws sso login --profile Goncalo`
2. `scripts/kubeconfig.sh`, then `export KUBECONFIG=~/.kube/innovatech-cs3`
3. `scripts/verify.sh` must end with 81 PASS.
4. Open one private browser window per person. Keycloak keeps one login per window.
5. Put my phone next to the laptop: the new employee in step 2 enrols it.
6. Optional: connect the Fontys lab VPN to show the VMs in vCenter.

## 2. The four employees

Each role has its own account and desktop, named after the role. To sign one in, I run the command, paste the user name and the secret, and type the six-digit code.

| Employee | Role | Command | What they can do |
|---|---|---|---|
| HR (`hr@innovatech.test`) | HR | `scripts/demo-login.sh hr` | Counters, employee list, **Onboard employee**, **Offboard**; Windows 10 desktop ws-1 with LibreOffice Writer, Thunderbird and Edge |
| Developer (`developer@innovatech.test`) | Developer | `scripts/demo-login.sh developer` | Own record only; Ubuntu desktop ws-2 with VS Code, Docker and Git |
| Finance (`finance@innovatech.test`) | Finance | `scripts/demo-login.sh finance` | Own record only; Windows 10 desktop ws-3 with LibreOffice Calc, GnuCash and Edge |
| IT Admin (`it@innovatech.test`) | IT admin | `scripts/demo-login.sh it` | Everything HR sees, the audit log and Grafana as Admin; Ubuntu desktop ws-4 with htop, nmap, Remmina and tcpdump |

After one sign-in, the same window opens the portal, the desktop and Grafana without a new login.

## 3. The pages to open

| Page | Address or place | Sign in as | What it shows |
|---|---|---|---|
| HR portal | `/` | HR or IT Admin | Counters per status, employees with what is happening to each, the onboard and offboard buttons |
| Own record | `/` | Developer or Finance | Only their own row |
| Audit log | `/audit` | IT Admin | Who did what, to whom, when, and the result |
| Remote desktop | `/desktop/` | Any employee | Their own workstation in the browser |
| Grafana | `/grafana/` | IT Admin | Dashboards **Innovatech: HR portal** and **Innovatech: cluster health** |
| Acceptance portal | `/test/` | HR | The release before it goes to production |
| Step Functions | AWS console, `innovatech-cs3-onboard` | | The onboarding workflow, step by step |
| CloudWatch Logs Insights | AWS console, `/innovatech-cs3/containers` | | Central logs, with e-mail addresses masked |
| Budgets and Cost Explorer | AWS console | | Cost per service and the budget alerts |
| GitHub Actions | `github.com/B1G77/innovatech-cs3` | | Tests, Terraform checks and the image push |
| vCenter | `https://vcenter.netlab.fontysict.nl` (VPN) | | The workstation VMs, one per employee |

## 4. The demo (about 20 minutes)

1. **Design.** I show the architecture diagram: AWS with the k3s cluster, the database, Keycloak and Guacamole, and the office in Netlab with fw01, mgmt01 and the workstations.
2. **Onboard.** As HR, I press **Onboard employee** and enter `Sophie Hall`, `sophie.hall@innovatech.test`, department `Finance`, role `finance`. The new row shows `onboarding` and the counter **Being onboarded** goes up. I note its id.
3. **Workflow.** In Step Functions I open the newest `onboard-<id>-...` run and follow the steps: CreateIdentity, CreateWorkstation, the baseline checks, ReleaseQuarantine, CreateDesktopAccess, Activate and NotifyFinished. As IT Admin, I open `/audit` and show HR's request.
4. **Roles.** As Developer, I show that the portal lists only that account's own record, and the desktop has VS Code and no finance apps. As Finance, I open the Windows 10 desktop with GnuCash on the taskbar.
5. **Monitoring.** As IT Admin, I open Grafana. Then I try Grafana as HR: it refuses HR with "IdP did not return a role attribute". That refusal is the rights check working.
6. **Logs.** In CloudWatch Logs Insights I query `/innovatech-cs3/containers` and show `***@innovatech.test` in place of the e-mail addresses.
7. **First login.** After 8 to 16 minutes Sophie shows `active`. I run `scripts/demo-login.sh temp <id>`, sign in as `sophie.hall@innovatech.test` in a new private window, scan the QR code with my phone, type the code and set a new password. Her desktop opens at `/desktop/`. My inbox has "Onboarding finished".
8. **Offboard.** As HR, I press **Offboard** on Sophie, read the question and press **Yes, offboard**. Within about a minute her desktop disconnects and a new login fails. My inbox has "Offboarding finished" with the name of her archive.
9. **Her work is kept.** `scripts/archive-files.sh list` shows Sophie's encrypted archive on srv01, kept for 90 days. `scripts/archive-files.sh restore <archive> /tmp/sophie` checks its SHA-256, decrypts it and unpacks her home folder.
10. **Code.** I show `terraform/`, `ansible/` and `k8s/` in the repository, the last GitHub Actions run and the output of `scripts/verify.sh`.

## 5. Where each requirement shows

| Requirement | Where I show it |
|---|---|
| FR-01, FR-02, FR-12, NFR-18: HR onboards without IT help | Step 2, HR's employee list |
| FR-03, FR-04, FR-05: identity, workstation, quarantine until the baseline passes | Step 3, the Step Functions run |
| FR-06: only the apps of the role | Step 4, the Developer and Finance desktops |
| FR-07, NFR-04: own desktop with single sign-on and MFA | Steps 4 and 7 |
| FR-08: e-mail when the workflow ends | Steps 7 and 8, my inbox |
| FR-09, FR-10, NFR-12: offboarding ends access fast | Step 8 (measured: 80 seconds) |
| FR-11, NFR-13: every action recorded | Step 3, the audit log |
| FR-13: anonymisation after 30 days | Schedule `innovatech-cs3-lifecycle-anonymise`, deliverable 03 |
| FR-14: each role sees only what it may | Steps 4 and 5 |
| FR-15: acceptance before production | `/test/` and the GitHub Actions run |
| FR-16: admins use roles, not keys | `scripts/kubeconfig.sh` opens the cluster through AWS SSM with my IAM role |
| FR-17, NFR-06: central logs, personal data masked | Step 6 |
| FR-18: dashboards and alerts | Step 5, deliverable 09 |
| FR-19, NFR-15: cost and budget alerts | Budgets and Cost Explorer, deliverable 13 |
| FR-20: licences | Deliverable 14 |
| FR-21: work files kept after offboarding | Step 9, `scripts/archive-files.sh` |
| NFR-01, NFR-02, NFR-03: Zero Trust, least privilege, no public addresses | `kubectl get networkpolicy -A` and `scripts/verify.sh`, deliverable 11 |
| NFR-07, NFR-08, NFR-09: survives failures and restores data | Deliverable 10, tests T-FAIL-01 to T-FAIL-05 |
| NFR-11: onboarding under 30 minutes | Step 3 (measured: 7 minutes 32 seconds) |
| NFR-14: everything is code in Git | Step 10 |

## 6. If something goes wrong

| Problem | Fix |
|---|---|
| Keycloak says the code is invalid | Run `scripts/demo-login.sh <role>` again for a fresh code |
| A desktop stays black | Move the mouse and wait a few seconds |
| Grafana opens with no dashboards (seen after each server outage) | `kubectl -n observability rollout restart deploy/kps-grafana`, then sign in again; the dashboards come back from their ConfigMaps |
| `kubectl` says "connection refused" | Run `scripts/kubeconfig.sh` again |
| The portal keeps loading and `kubectl` cannot connect after `scripts/kubeconfig.sh` | The k3s server node is stuck (seen on 2 and 9 Dec): `aws ec2 reboot-instances --instance-ids <server id>`; nodes are Ready again after about 5 minutes. Then restart Guacamole (next row) and Grafana (row above) |
| Guacamole refuses the workflow's admin login, or `scripts/verify.sh` fails only that check | Guacamole lost its database connection during an outage: `kubectl -n desktop rollout restart deploy/guacamole` |
| A Windows desktop does not open, and Systems Manager shows it as ConnectionLost | Windows hung inside the VM: reset it in vCenter (Power, Reset); it is Online again after about 2 minutes |
| AWS says the token expired | `aws sso login --profile Goncalo` |
| The onboarding shows `failed` | The audit log names the failed step; press **Retry failed workflow** |
| The workflow waits at `WaitBaseline` for more than 10 minutes | In the AWS console, Systems Manager, State Manager: select `innovatech-cs3-ansible-ws-<role>` (Windows: `innovatech-cs3-windows-ws-<role>`) and press **Apply association now** |

## 7. After the demo

I leave the platform running for the feedback meetings after the delivery. When they are over, I run `scripts/destroy.sh`.
