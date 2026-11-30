---
title: Innovatech Case Study 3: Demo guide
subtitle: Sign-in, demo script and where to show what
author: Gonçalo Garcia Queiroz Barradas
date: 30 November 2026
---

My own guide for the live demo. It holds no secrets: `scripts/demo-login.sh` copies each one to the clipboard when I need it. Base URL: `https://d3opkld0ql7lp7.cloudfront.net`.

## 1. Thirty minutes before the meeting

1. `aws sso login --profile Goncalo` (the session lasts a few hours).
2. `scripts/kubeconfig.sh` opens the cluster tunnel; `export KUBECONFIG=~/.kube/innovatech-cs3`.
3. `scripts/verify.sh` must end with 81 PASS. If a check fails, runbook R3 in the operational documentation covers the portal.
4. Connect the Fontys lab VPN, so vCenter (`https://vcenter.netlab.fontysict.nl`) opens.
5. Open one private browser window per person I show: HR, IT and one employee. Keycloak keeps one login per window, so two people in one window overwrite each other.
6. Put the authenticator app on my phone next to the laptop: the new employee of the live demo enrols in it.
7. In the AWS console (eu-central-1), open three tabs: Step Functions `innovatech-cs3-onboard`, CloudWatch Logs Insights, and AWS Budgets.

## 2. Signing in

Run `scripts/demo-login.sh` without arguments for the list of sites and accounts. For one account:

```bash
scripts/demo-login.sh test-hr
```

It prints the user name, copies the secret to the clipboard and prints the current TOTP code. A code works once; the script waits for a fresh one when fewer than 8 seconds remain. After one login, the same window opens the portal, the desktop and Grafana without a new login (single sign-on through Keycloak).

| Account | Role | What it shows |
|---|---|---|
| `test-hr` | HR | Employee list, **Onboard employee**, **Offboard**, the acceptance portal at `/test/` |
| `test-it` | IT admin | Everything HR sees, plus the audit log at `/audit` and Grafana at `/grafana/` |
| `test-developer`, `test-finance` | Employee | Only their own record; the employee list and the audit log answer 403 |
| `vera` | Finance employee 26 | Own desktop `ws-26`: LibreOffice Calc and GnuCash |
| `dana`, `rosa` | Developer employees 15 and 19 | Own desktop: VS Code, Docker, Git |
| `tess` | HR employee 20 | Own desktop: LibreOffice Writer and Thunderbird |
| `ivo` | IT employee 18 | Own desktop: htop, nmap, Remmina, tcpdump; Grafana as Admin |

Grafana admits the IT role only. An HR or employee account gets "Login failed: IdP did not return a role attribute". That message is the rights check working, so I can show it on purpose.

The acceptance portal (`/test/`) keeps its own session: press **Sign in** there, and Keycloak signs me in without asking again.

The Keycloak admin console is closed to the internet (the load balancer answers 403). To show it: `kubectl -n identity port-forward svc/keycloak 8080`, then `http://localhost:8080/auth/admin/`, user `admin`, with the value `keycloak_admin_password` from the secret `innovatech-cs3/identity`.

## 3. Demo script (about 20 minutes)

**A. The design in one minute.** Show the architecture diagram: AWS with k3s, RDS, Keycloak, Guacamole and the lifecycle workflows; the Netlab office with fw01, mgmt01 and the workstations; the VPN between them.

**B. Start an onboarding (HR).** In the HR window, sign in as `test-hr` and press **Onboard employee**. Use an invented person, for example name `Noor Analyst`, e-mail `noor.fin@innovatech.test`, department `Finance`, role `finance`. The row appears with status `onboarding`. Note its id. The workflow needs about 8 minutes until `active` and about 9 until the desktop opens, so the next steps fill that time.

**C. Follow the workflow (IT).** In the Step Functions tab, open the newest execution `onboard-<id>-...` and show the graph: CreateIdentity, CreateWorkstation (mgmt01 clones the VM in vCenter), the baseline checks, ReleaseQuarantine (fw01 clears the VM), CreateDesktopAccess, Activate and NotifyFinished. In vCenter the new VM `ws-<id>` appears. In the IT window, `/audit` shows who asked for it and when.

**D. Role-based desktops.** Open `vera` (finance) in the employee window, then `/desktop/`: her own desktop opens in the browser, with GnuCash and LibreOffice Calc in the app grid. Sign out, then open `dana` (developer): VS Code and Docker, and no finance applications. Point out that Guacamole lists only the employee's own connection.

**E. Monitoring and logs (IT).** In Grafana open **Innovatech: HR portal** (requests, status codes, latency) and **Innovatech: cluster health**. In CloudWatch Logs Insights, query `/innovatech-cs3/containers` and show that e-mail addresses appear as `***@innovatech.test`.

**F. Zero Trust in the cluster.** In a terminal: `kubectl get networkpolicy -A` (default-deny everywhere), and the verify output lines "hr-portal reaches the database" and "hr-test cannot reach the database". Then `scripts/verify-client.sh status`: the script client stays off outside tests.

**G. First login of the new employee.** When the row shows `active`, play IT: `scripts/demo-login.sh temp <id>` copies the temporary secret. In a fresh private window open the portal, sign in as `noor.fin@innovatech.test` with that secret. Keycloak shows a QR code: scan it with the phone and type the code. Then it asks for a new password. The portal shows only Noor's own record; `/desktop/` opens `ws-<id>` with the finance applications. My inbox has the mail "Onboarding finished".

**H. Offboarding.** In the HR window press **Offboard** on Noor. Keep Noor's desktop window open: within about a minute the desktop disconnects, a reconnect fails and a new login says the account is disabled. After about a minute the workflow ends; vCenter shows the powered-off `ws-<id>-archived-<date>` with a snapshot, and my inbox has "Offboarding finished".

## 4. If the teacher asks

| Question | Where I show it |
|---|---|
| Where is the infrastructure code? | `terraform/` (eight roots), `k8s/`, `ansible/`; deliverable 02 §10 |
| How do you prove it works? | `scripts/verify.sh` (81 checks) and deliverable 10, with the evidence files in `docs/evidence/` |
| What happens on failure? | Deliverable 10: T-FAIL-01 to T-FAIL-05 (portal pod loss, worker drain, cluster rebuild, database restore, Keycloak recovery) and the Guacamole outage with retry (T-LC-10, T-LC-11) |
| How is a workstation hardened? | Deliverable 11 §3: quarantine on fw01 until every baseline association reports Success, nftables host firewall, no SSH, AppArmor, auditd, automatic updates |
| Micro-segmentation? | Deliverable 11 §4: four layers; `kubectl get networkpolicy -A`; fw01 rules in `ansible/roles/office_firewall/templates/nftables.conf.j2` |
| Who may do what? | Deliverable 05 (IAM) and the account matrix printed by `scripts/verify.sh` |
| What does it cost? | Deliverable 13: about 0.23 USD per working hour, about 270 USD per month for production 24/7; AWS Budgets tab |
| Why k3s and not EKS? | The sandbox denies EKS; k3s keeps the cluster in AWS with identity, data and logs, without a control-plane fee (deliverable 02 §2) |
| Why Keycloak? | One identity provider for the portal, the desktops and Grafana, with MFA (deliverable 04) |
| Personal data? | Invented persons only; Fluent Bit masks e-mail addresses; anonymisation 30 days after offboarding (FR-13) |
| What would you do next? | Deliverable 11 §8: HTTPS to the ALB once there is a domain, policies for kube-system, a CNI that applies policy before pod start |

## 5. When something goes wrong

| Problem | Fix |
|---|---|
| A desktop stays black | Move the mouse or press a key, and wait a few seconds while RDP draws the screen. Since the fix of defect D-23 the session no longer locks |
| A "Welcome" window covers the desktop | GNOME shows it in the first session of an account: press **Next** until it closes |
| Keycloak says the code is invalid | The code was used or expired: run `scripts/demo-login.sh <account>` again for a fresh one |
| `kubectl` answers "connection refused" | The tunnel dropped: run `scripts/kubeconfig.sh` again |
| AWS commands say the token expired | `aws sso login --profile Goncalo` |
| The onboarding shows `failed` | Show it: the audit log and the mail "Onboarding failed" name the failed step. Press **Retry failed workflow** (runbook R5) |
| The portal answers 502 or 503 | `kubectl -n hr-portal get pods`; runbook R3 |

## 6. After the meeting

Run `scripts/destroy.sh`. It removes the cluster, the NAT gateway and the load balancer and stops the database; the employee data and the office VMs stay.
