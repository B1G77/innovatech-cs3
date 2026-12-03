---
title: "Innovatech Case Study 3: Cost management report"
subtitle: "Budget, measured spend, cost per working session and the production estimate (REQ-NCA-P3-11, P3-12, FR-19, NFR-15)"
author: Gonçalo Garcia Queiroz Barradas
date: 30 November 2026
---

I used AI to complement my work on this document, within the amber zone of the Fontys AI policy. I reviewed all of its output myself, and the AI usage log in docs/ai-usage-log.md records each session.

The figures come from AWS Cost Explorer (unblended cost, account 286439316079, all regions). Cost Explorer runs about one day behind, so the numbers for 29 and 30 November are not final in this version.

## 1. How I manage cost

| Measure | Where | Effect |
|---|---|---|
| Session model: the cluster, the NAT gateway and the ALB exist only while I work | `scripts/deploy.sh`, `scripts/destroy.sh` | The most expensive resources cost nothing between sessions |
| The database stops after every session | `scripts/destroy.sh` | RDS charges only storage while stopped; AWS starts it after seven days, so I check it during a longer break |
| `destroy.sh` fails when a CS3 instance or NAT gateway is still running | `scripts/destroy.sh` | Nothing runs overnight by mistake |
| Budget `innovatech-cs3-monthly`: USD 50 per month, e-mail at 50, 80 and 100 % actual and 100 % forecast | `terraform/ops/alerts.tf` | Early warning by e-mail through SNS topic `innovatech-cs3-alerts` |
| Small, burstable instance types: t3.small server, 2 × t3.medium agents, db.t3.micro | `terraform/platform`, `terraform/data` | Enough for the portal at 10 concurrent users (p95 731 ms, test T-PERF-01) |
| One NAT gateway, single-AZ database | `terraform/network`, `terraform/data` | Lower cost; the availability trade-off is in the Architecture Design §11 |
| Log retention per log group (14 to 90 days) | `terraform/ops/logs.tf` | CloudWatch storage does not grow without limit |
| Pay-per-request services for the workflows (Lambda, Step Functions) | `terraform/lifecycle` | Idle workflows cost nothing |

The licence and pay-per-use model of each service is in `docs/licensing.md`.

## 2. Measured spend in November 2026

The sandbox account cannot activate cost-allocation tags (`ce:ListCostAllocationTags` is denied in the Fontys member account), so Cost Explorer cannot split costs by the `Case` tag. Case Study 2 used the same account earlier in November. I separate the two cases by date instead: the last CS2 charges fall on 18 November, the day I destroyed its stack and made the first CS3 commit.

| Period | What ran | Cost (USD) |
|---|---|---|
| 1 to 10 November | Case Study 2 (Elastic/OpenSearch SOAR stack, Route 53 Resolver endpoints, NAT, EC2) | 89.28 (incl. 17.84 tax for the month) |
| 11 to 29 November | CS2 until its destruction on 18 November, then CS3 | 13.56 |
| **1 to 29 November** | | **102.85** |

The 18 November total of 10.91 USD mixes both cases: at least 5.82 of it is CS2 (Route 53 4.27, OpenSearch 1.55), plus most of that day's VPC charge. From 19 to 29 November only CS3 ran, and the account cost **2.57 USD**: 0.10 USD per day between sessions, 0.60 on 23 November and 1.06 on 29 November (partial day, first full deploy with the VPN).

| Service, 11 to 29 November | USD | Source |
|---|---|---|
| Route 53 | 4.27 | CS2 Resolver endpoints, 18 November only |
| Virtual Private Cloud | 3.36 | CS2 NAT on 18 November; CS3 NAT per session; CS3 Site-to-Site VPN from 29 November |
| OpenSearch | 1.55 | CS2, 18 November only |
| EC2 - Other (EBS, NAT data) | 1.54 | CS3 sessions |
| RDS | 1.28 | CS3 database |
| EC2 compute | 0.84 | CS3 sessions |
| Elastic Load Balancing | 0.24 | CS3 sessions |
| Secrets Manager, CloudWatch, Cost Explorer API, GuardDuty, SSM, Step Functions, S3, KMS | 0.48 | CS3 persistent services; GuardDuty (0.06) runs at account level, outside the CS3 code |

**Budget result.** The account passed USD 50 in the first ten days of November, before CS3 had a single resource. CS2's Route 53 Resolver endpoints (31.32 USD) and OpenSearch domain (10.84 USD) made up most of it. CS3 itself stays far below the budget: its persistent parts cost about 0.10 USD per day before the VPN existed and about 1.30 USD per day with it, and every other expensive part exists only per session. `docs/parts/monitoring.md` explains the split.

## 3. Cost per working session and per day

| Item | Price model | Estimate |
|---|---|---|
| Cluster: 1 × t3.small + 2 × t3.medium, 80 GB gp3 | per hour | about 0.13 USD/h |
| NAT gateway | per hour + per GB | about 0.05 USD/h + traffic |
| ALB | per hour + LCU | about 0.03 USD/h |
| RDS db.t3.micro running | per hour | about 0.02 USD/h |
| **Working session** | | **about 0.23 USD per hour**, so about 1 USD for a four-hour session |
| Site-to-Site VPN (persistent) | per hour | 1.20 USD/day |
| Everything else between sessions: 5 secrets (plus one first-login password per new employee), stopped RDS storage, CloudWatch, ECR, S3 | per secret-month, per GB-month | 0.10 USD/day, measured 19 to 28 November |
| **Between sessions** | | **about 1.30 USD per day**, 92 % of it the VPN |

**Measured, 29 November.** Cost Explorer showed 1.59 USD for 29 November on the morning of 30 November, still marked as an estimate: Virtual Private Cloud 1.26 (the Site-to-Site VPN all day plus the NAT gateway), EC2 - Other 0.17 (EBS, NAT data), RDS 0.08, EC2 compute 0.04, Systems Manager 0.02, CloudWatch and Secrets Manager 0.02. The VPN makes up most of the day, as the table above predicts. Cost Explorer had no figures for 30 November yet.

**The session of 29 to 30 November.** The cluster, NAT gateway and ALB ran from 23:33 UTC on 29 November to 03:38 UTC on 30 November: about 4.1 hours, so about 1 USD at 0.23 USD per hour. The session ran the real workstation tests, so the Netlab VMs did the heavy work; Netlab costs Innovatech nothing in this setup.

**Month at this rate.** Twenty four-hour sessions cost about 18 USD; thirty idle days with the VPN cost about 39 USD. That makes about 57 USD per month, **above the 50 USD budget**. Without the VPN the month costs about 21 USD.

**Saving option.** Deleting the VPN between working days saves about 1.20 USD per day. It needs a new fw01 configuration each time (new tunnel addresses and keys). The VPN stays up until the final demo.

## 4. Cost per environment

Acceptance (`hr-test`) and production (`hr-portal`) share the cluster, so AWS bills no separate amount for them. The estimate splits the node cost by the CPU and memory requests of each namespace (method in `docs/parts/monitoring.md`). Measured on 30 November (T-COST-02), as the mean of each namespace's share of the CPU and memory requests of running pods: production `hr-portal` and acceptance `hr-test` each take about 7.2 % of the node cost (about 0.009 USD per hour each). They run the same two pods with the same requests. Monitoring, Keycloak, Guacamole and kube-system are shared platform cost (about 86 %), and monitoring alone takes about 39 %.

## 5. Production estimate

In production the platform runs 24/7. The monthly figures use the on-demand list prices for eu-central-1 from the AWS price list files, effective 1 November 2026, at 730 hours per month:

| Item | Sandbox (session model) | Production 24/7 |
|---|---|---|
| Cluster (3 nodes) | per session | about 95 USD |
| NAT gateway | per session | about 38 USD per zone; 76 USD with one per zone |
| ALB | per session | about 20 USD |
| RDS | db.t3.micro, single-AZ, stopped between sessions | db.t3.small Multi-AZ with 20 GB gp2, about 67 USD |
| VPN | 36 USD | 36 USD |
| CloudWatch, Secrets Manager, ECR, S3, Lambda, Step Functions | a few USD | about 15 USD |
| **Total** | **about 57 USD per month at 20 working sessions** | **about 270 USD per month; 310 USD with a NAT gateway per zone** |

A one-year Compute Savings Plan or reserved instances lower the EC2 and RDS part by about a third. Innovatech has no real employees (Analysis & Requirements, A1), so this report gives no cost per employee; at this size the platform cost hardly depends on the number of users. The commercial alternative in `docs/licensing.md` §4 adds a licence per user: Microsoft 365 Business Premium, which includes Entra ID P1 and Intune, lists at 22 USD per user per month with a yearly commitment.

## 6. Recommendations

1. Keep the session model until the platform goes to production; check `scripts/destroy.sh` output at the end of every session.
2. Ask the account owner to activate the `Case` and `Project` cost-allocation tags, so the next report splits costs by case instead of by date.
3. Set the budget per case once tags work, and add a daily anomaly alert (AWS Cost Anomaly Detection) for services that should not appear, such as Route 53 Resolver.
4. Remove the VPN between working periods, or automate its creation together with the fw01 configuration.
