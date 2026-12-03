---
title: Innovatech Case Study 3: Licensing and pay-per-use overview
subtitle: What every component costs and under which licence it runs (REQ-NCA-P3-08, FR-20)
author: Gonçalo Garcia Queiroz Barradas
date: 30 November 2026
---

I used AI to complement my work on this document, within the amber zone of the Fontys AI policy. I reviewed all of its output myself, and the AI usage log in docs/ai-usage-log.md records each session.

The AWS prices are on-demand list prices for eu-central-1 (Frankfurt) without free tier. The sandbox denies the AWS Pricing API, so I checked every price in the public AWS price list files (effective 1 November 2026) on 30 November.

## 1. Two cost models

The solution mixes two models.

* **Pay-per-use (AWS).** I pay per hour, per GB or per request, with no contract. A resource that does not exist costs nothing. That is why `scripts/destroy.sh` removes the cluster, the NAT gateway and the ALB after every working session, and stops the database.
* **Open-source licences.** Every piece of software inside the cluster and on the workstations is free to use. The licence sets the conditions: keep the notice (Apache 2.0, MIT), share changes to the code when you distribute it (GPL), or also share them when you offer the software as a network service (AGPL).

The one commercial licence in the design is VMware vSphere. Fontys provides it for the netlab; a real Innovatech office would pay a subscription per CPU core.

## 2. AWS services: pay-per-use

| Service | What I use it for | Price model | List price | Runs |
|---|---|---|---|---|
| EC2 | k3s server (t3.small) and 2 agents (t3.medium) | Per second, per instance type | t3.small $0.024/h, t3.medium $0.048/h | Per session |
| EBS gp3 | Node disks, 20 + 2 × 30 GB | Per GB-month | $0.0952 per GB-month | Per session |
| NAT gateway | Internet for the private nodes | Per hour + per GB processed | $0.052/h + $0.052/GB | Per session |
| Application Load Balancer | Origin for CloudFront | Per hour + per capacity unit | $0.027/h + $0.008 per LCU-hour | Per session |
| CloudFront | HTTPS entry point | Per GB out + per request | First 1 TB and 10 million requests per month free | Persistent, idle = $0 |
| RDS PostgreSQL | db.t3.micro, single-AZ, 20 GB gp2 | Per instance hour + per GB-month | about $0.021/h; gp2 $0.137 per GB-month | Persistent, stopped between sessions |
| Site-to-Site VPN | Tunnel to the office | Per connection hour + data out | $0.05/h | Persistent |
| Secrets Manager | Database, Keycloak, Guacamole and workstation logins | Per secret per month + per 10,000 API calls | $0.40 per secret-month | Persistent |
| Systems Manager | Hybrid nodes, Run Command, State Manager, Parameter Store | Per Run Command call and per Session Manager session for hybrid nodes; standard parameters free | Small: cents per month at this scale | Persistent |
| Step Functions (standard) | Onboarding and offboarding | Per state transition | $0.025 per 1,000 transitions (4,000 free each month) | Persistent, idle = $0 |
| Lambda | Workflow steps and the poller | Per request + per GB-second | Free tier covers this project | Persistent, idle = $0 |
| CloudWatch Logs | Application, Kubernetes, node, audit and flow logs | Per GB ingested + per GB-month stored | $0.63/GB ingested; $0.0324 per GB-month | Persistent |
| ECR | Portal container image | Per GB-month | $0.10 per GB-month | Persistent |
| S3 | Terraform state, Ansible bundle | Per GB-month + requests | $0.0245 per GB-month | Persistent |
| SNS | Alert e-mails from Budgets and CloudWatch alarms | Per notification | First 1,000 e-mails per month free, then $2 per 100,000 | Persistent, idle = $0 |
| AWS Budgets, Cost Explorer | Budget alerts, cost reports | Two budgets free; Cost Explorer UI free | $0 | Persistent |

**What a working session costs.** Three nodes with their disks ($0.13), the NAT gateway ($0.052) and the ALB ($0.027) come to about $0.21 per hour plus traffic. The database adds about $0.02 per hour while it runs. The persistent parts cost about $1.30 per day: the VPN $1.20, and secrets, logs and storage the rest ($0.10 per day measured in Cost Explorer before the VPN existed). `docs/cost-report.md` has the measured numbers.

**What would change in production.** The cluster and the database would run 24/7, the database in Multi-AZ, with a NAT gateway per zone. A one-year Savings Plan or Reserved Instances would then cut the EC2 and RDS hours by about a third.

## 3. Software licences

| Component | Where | Licence | What it means for Innovatech |
|---|---|---|---|
| k3s | Container platform | Apache 2.0 | Free, also commercially; keep the notice |
| Traefik | Ingress in k3s | MIT | Free |
| Keycloak | Identity provider | Apache 2.0 | Free; paid support exists (Red Hat build of Keycloak) |
| Apache Guacamole | Desktop in the browser | Apache 2.0 | Free |
| Prometheus, Alertmanager, kube-prometheus-stack | Metrics and alerts | Apache 2.0 | Free |
| Grafana OSS | Dashboards | AGPL v3 | Free to run as is; if Innovatech changed Grafana's own code and offered it to users, it would have to publish those changes |
| Fluent Bit | Log shipping | Apache 2.0 | Free |
| PostgreSQL | Database engine (in RDS) | PostgreSQL licence (BSD-style) | Free; RDS charges for the managed service, not for the licence |
| Python, FastAPI and the portal's libraries | HR portal | PSF, MIT, BSD | Free |
| Ubuntu Server and Desktop 24.04 | Nodes, office VMs | Free (mostly GPL and other open licences) | Ubuntu Pro (extended security updates) is free for up to 5 machines, paid per machine above that |
| strongSwan, FRR, nftables, Suricata | fw01 | GPL v2 | Free; Innovatech runs them and distributes no changed versions |
| xrdp | Remote desktop on the workstation | Apache 2.0 | Free |
| LibreOffice, Thunderbird | HR and finance workstations | MPL 2.0 | Free |
| GnuCash | Finance workstation | GPL v2+ | Free |
| Visual Studio Code | Developer workstation | Microsoft licence (free), built from MIT-licensed source | Free to use; the Microsoft build has telemetry and its own terms |
| Docker Engine (`docker.io`) | Developer workstation | Apache 2.0 | Free (Docker Desktop, which needs a paid plan for larger companies, is not used) |
| Ansible (ansible-core) | Configuration of the office VMs | GPL v3 | Free |
| Terraform | Infrastructure as code | Business Source Licence 1.1 | Free for this use: Innovatech does not sell a competing product. OpenTofu (MPL 2.0) is the open-source drop-in |
| VMware vSphere | Office VMs | Commercial subscription per CPU core | Paid by Fontys in this project |
| Windows 10 Education 22H2 | HR and Finance workstations (since 2 December) | Microsoft volume licence for education, through the Fontys Netlab template | Covered by Fontys for this project. Innovatech needs its own Windows Pro or Enterprise licence per desktop. Microsoft ended Windows 10 support on 14 October 2025, so in production the desktops move to Windows 11 |
| Chocolatey (community edition) | Installs the apps on the Windows workstations | Apache 2.0 | Free; the business edition adds a private package source |

## 4. The commercial alternative

The usual commercial stack for the same job is Microsoft 365 with Microsoft Entra ID (identity), Intune (device enrolment, baseline and app deployment) and Windows desktops, or Azure Virtual Desktop. It replaces Keycloak, the Ansible baseline and Guacamole with managed services. Microsoft 365 Business Premium, which includes Entra ID P1 and Intune, lists at 22 USD per user per month with a yearly commitment. Windows licences for the desktops come on top. For Innovatech that trades a monthly cost per employee for less work to run the platform. I chose the open-source stack because the case asks to build and understand the platform, and because it has no licence cost in the sandbox.
