---
title: LO4 Manage & Control Enhanced: Evidence
subtitle: Innovatech Case Study 3 · central logs, monitoring, alerts, cost control, runbooks and recovery
author: Gonçalo Garcia Queiroz Barradas (SN 5299543)
date: 2 December 2026
footer: Gonçalo Barradas
code_font: Arial
---

# About this evidence

**Purpose.** This document shows how Innovatech can run and control the new lifecycle platform: central logs with personal data masked, dashboards and alerts that reach a person, a budget and cost reports, runbooks for the daily work, failure tests with measured recovery, and one script that checks the whole platform.

**Learning outcome.** *After conducting methodical research, you are able to advise and design an architecture based on the analyzed requirements of a large SME that considers management aspects and -processes and complies with laws and regulations.*

**How it was produced.** I compared the options for logs, alerts and cost reporting within the limits of the Fontys sandbox. I wrote the logging and monitoring configuration, the cost report, the licensing overview and eleven runbooks. Then I tested the platform in the session of 29 and 30 November with invented test employees, and broke parts of it on purpose.

| ID | What it shows | Requirement | Result |
|---|---|---|---|
| T-MON-01, T-MON-02 | Central logs in CloudWatch, retention per log type, e-mail addresses masked | P3-05 (FR-17, NFR-17, NFR-06) | pass |
| T-LC-14 | One request traced from the portal to CloudTrail | P3-01, P3-05 (FR-11, FR-17, NFR-13) | pass |
| T-MON-03 | Prometheus targets and two Grafana dashboards | P3-11 (FR-18) | pass after fix D-13 |
| T-MON-04 | `PortalDown` fires and clears; the alarm e-mail arrives | P3-11 (FR-18) | pass |
| T-COST-01 to 03 | Budget, cost per service and per environment, no session parts left after a teardown | P3-11, P3-12 (FR-19, NFR-15) | 2 pass, T-COST-01 partly |
| T-FAIL-01 to 05 | Failure tests with measured recovery | Design for failure (NFR-07 to NFR-09) | 5 pass |
| `verify.sh` | 81 automatic checks against a deployed session | all | 81 PASS on 30 November |
| `licensing.md` | Licence and pay-per-use model of every component | P3-08 (FR-20) | Document |

# 1. Research and analysis

The case asks for log parsing and management for the application, Kubernetes and the cloud (P3-05), monitoring of health, performance and cost (P3-11), cost management and reporting (P3-12) and a licensing and pay-per-use overview (P3-08). GDPR and design for failure apply to all of it. The sandbox set limits: the cluster lives for one working session, and the Fontys member account cannot activate cost-allocation tags.

| Question | Options | Choice | Reason |
|---|---|---|---|
| Log store | CloudWatch Logs; a separate log store such as the CS2 OpenSearch domain | Fluent Bit to CloudWatch Logs, searched with Logs Insights (Fluent Bit, n.d.; Amazon Web Services, n.d.-a) | The log groups live in the persistent root `terraform/ops`, so they outlive the cluster. Logging costs a few cents a month; the CS2 OpenSearch domain cost 10.84 USD in early November |
| Alert e-mail | Alertmanager with an SNS access key; CloudWatch alarms to SNS | CloudWatch alarms to SNS | An access key in the cluster is a long-lived credential. The outer layer also works when the whole cluster is down |
| Cloud audit trail | A second trail of my own; the Fontys trail `fhict-security-trail` | The Fontys trail | A second trail doubles the cost and adds nothing |
| Cost per case | Budget filtered on tag `Case=cs3`; budget on the whole account | Whole account, split by date | The account gets a deny on `ce:ListCostAllocationTags`, so a tag filter would count nothing |
| Cost per environment | Separate bills; share of the CPU and memory requests | Estimate per namespace | `hr-portal` and `hr-test` share the same nodes, so AWS cannot split them |

# 2. Advice and design

![Logical architecture: services in AWS, workstations in the Fontys netlab](../diagrams/architecture.png)

**Management processes.**

- *Sessions:* `scripts/deploy.sh` builds the cluster, `scripts/verify.sh` checks it and `scripts/destroy.sh` removes the nodes, the NAT gateway and the ALB and stops the database (runbook R1).
- *Alerts:* six Prometheus rules (`PortalDown`, `PortalHighErrorRate`, `PortalSlow`, `NodeNotReady`, `DesktopGatewayDown`, `LogShippingDown`; Prometheus Authors, n.d.) and eight CloudWatch alarms. Runbook R9 gives the first response.
- *Changes:* through Git and CI. A new portal image runs in acceptance (`hr-test`) and passes a smoke test before production (T-PORT-05).
- *Incidents:* a failed workflow sets the employee to `failed`, the audit log names the failed step, and HR selects **Retry failed workflow** (R5). Runbooks R10 and R11 cover secret rotation and the restore of an offboarded employee's work files.

**Laws and regulations.** *GDPR* (European Parliament and Council of the European Union, 2016): logs can hold employee e-mail addresses, so a Lua filter masks them on the node before they reach AWS. Each log type has its own retention: 14 days for Lambda and flow logs, 30 days for containers, nodes and PostgreSQL, 90 days for the Kubernetes audit log, because misuse often comes to light late. A scheduled job anonymises offboarded records after 30 days (T-LC-13). The data stays in eu-central-1 and the Fontys netlab; only CloudFront's edge cache may serve from North America (price class 100).

**Cost and licensing.** A working session costs about 0.23 USD per hour. Between sessions the platform costs about 1.30 USD per day, 92 % of it the Site-to-Site VPN. A month with twenty four-hour sessions and the VPN always on comes to about 57 USD, above the 50 USD budget; without the VPN about 21 USD. In production, running 24/7, I estimate about 270 USD per month, or 310 USD with a NAT gateway per zone (Amazon Web Services, 2026). The budget sends its notices through the same SNS topic (Amazon Web Services, n.d.-b). All software in the cluster and on the Ubuntu workstations is free to use. The licences differ: Apache 2.0 for k3s, Keycloak, Guacamole, Prometheus and Fluent Bit, AGPL v3 for Grafana. Terraform uses the Business Source Licence, which allows this use. VMware vSphere is a commercial licence; Fontys pays it here. Since 2 December the HR and Finance desktops run Windows 10 Education, cloned from a Fontys Netlab template; `docs/licensing.md` lists that licence and the end of Windows 10 support on 14 October 2025, a risk Innovatech would close with Windows 11. The commercial alternative, Microsoft 365 Business Premium with Entra ID and Intune, lists at 22 USD per user per month with a yearly commitment.

# 3. Realization and tests

## T-MON-01, T-MON-02, T-LC-14 Central logs, masking and the audit trail

![Audit log as IT Admin: who did what, to which employee, when, and the result](img/audit-log.png)

**What I did.** Fluent Bit 5.1.5 runs as a DaemonSet on all three nodes. It ships container logs, the node journal and the Kubernetes audit log to CloudWatch, with a retention set on every log group. A probe pod in `verify.sh` logs an invented address; the check passes only when CloudWatch holds the masked form `***@innovatech.test` and no plain copy. As `test-it` I also traced employee 15: `/audit` shows all 9 rows with the HR requester, the workflow actor, UTC times and the outcome, and each execution ARN leads to Step Functions and to CloudTrail events at the same times.

**What it proves.** An admin finds the logs of the cluster and AWS in one place (the drop logs of fw01 and the workstations stay in their local journals), and the masking happens on the node, before a record reaches AWS. Every lifecycle run is traceable from the HR request to the cloud API call (NFR-13), which is the accountability GDPR asks for. Defect D-05 was a related leak: the portal access log kept OIDC callback query strings. After the fix, 35 callback lines in 24 hours held none.

## T-MON-03 Dashboards

![Innovatech: HR portal dashboard under a load of 10 users](../evidence/2026-11-29-session/T-MON-03-innovatech-portal.png)

**What I did.** I put 10 users on `/api/employees` for 180 seconds: 3,016 requests, all 200, p95 774 ms. Grafana showed the traffic, status codes, latency and node health. No Prometheus target was down. Only the `it-admin` group enters Grafana, through Keycloak with MFA.

**What it proves.** An operator sees the health of the portal and the cluster on two screens. On the way I found D-13: Grafana ran at its 256Mi memory limit and answered 503. I raised the limit to 768Mi; it now settles at about 320Mi.

## T-MON-04 Alerts reach a person

**What I did.** I scaled the production portal to zero. `PortalDown` was pending after about 1 minute and firing in Alertmanager after about 3 minutes. After I scaled back to 2, it cleared 30 seconds later. On 30 November at 09:15 UTC I forced the CloudWatch alarm `innovatech-cs3-alb-unhealthy`. SNS delivered it to the confirmed subscriber and the e-mail arrived in the inbox.

**What it proves.** A failure reaches a person by e-mail. The CloudWatch path does not depend on the cluster, so it also works when the cluster is down. The first e-mail test could not run: the SNS subscription stayed unconfirmed until 30 November, which was also the one FAIL in the rebuild test (T-FAIL-03). `verify.sh` checks for a confirmed subscription on every run.

## T-COST-01 to T-COST-03 Budget and cost reports

**What I did.** Budget `innovatech-cs3-monthly` is 50 USD with notices at 50, 80 and 100 % actual and 100 % forecast, all to the SNS topic. In Cost Explorer the service charges for 11 to 29 November add up to the account total of 13.56 USD. From 19 to 29 November only CS3 ran, and the account cost 2.57 USD. From the CPU and memory requests, `hr-portal` and `hr-test` each take about 7.2 % of the node cost; monitoring alone takes about 39 %. After `destroy.sh` no nodes, NAT gateway, ALB or Elastic IP were left, and RDS was `stopped` 6 minutes after the destroy started.

**What it proves.** Cost is visible per service and per environment, and a session leaves only the persistent parts running: the VPN and the stopped database cost about 1.30 USD per day. T-COST-01 is only partly passed: the account spend of 103.51 USD is over budget because of CS2 (1 to 18 November). The destroy test also found a gap: CloudFront kept the deleted ALB as origin. `scripts/destroy.d/70-cloudfront.sh` now resets it.

## `scripts/verify.sh`: one health check for the platform

**What I did.** `verify.sh` and its parts in `scripts/verify.d/` check nodes, network policies, the account matrix (29 verdicts), the edge, logs, masking, Grafana, Prometheus, the budget, the desktop gateway, the lifecycle schedules and cluster roles. I recorded seven runs: run 1 had 75 PASS and 3 FAIL, run 5 80 of 80 after D-12, and run 7 on 30 November 81 of 81 after two security fixes. The demo starts only when it ends with 81 PASS.

**What it proves.** One command tells an operator whether the platform is healthy. Some fixes added their own check, for example D-12 (no RDS master login left in the cluster) and the Keycloak client `verify` that must be off, so those faults cannot come back unnoticed.

## T-FAIL-01 to T-FAIL-05 Failure and recovery

| Test | Failure injected | Measured |
|---|---|---|
| T-FAIL-01 | One portal pod deleted | 348 of 349 requests OK, one in-flight 502; replacement Ready in < 80 s |
| T-FAIL-02 | One worker drained | 932 of 932 requests and 9 of 9 sign-ins OK (retest after D-10, D-22) |
| T-FAIL-03 | Cluster destroyed and rebuilt | All 8 employee rows identical; verify 77 PASS, 1 FAIL (SNS not confirmed) |
| T-FAIL-04 | Database restored to a new instance | Restore to 22:20:34Z in 10 min 6 s; the row matches |
| T-FAIL-05 | Keycloak pod restarted | Sign-in unavailable about 51 s; existing tokens kept working |

**What it proves.** The portal survives the loss of a pod and a node, and the data survives a rebuild and can be restored. The first two drain runs failed: Keycloak and Traefik each ran one replica (D-10, D-22). Both now run two replicas over two zones with a disruption budget, and runbook R2 restarts the portal after an uncordon so it spreads over both zones again. The test plan has 50 cases: 47 pass and 3 partly pass. I logged 26 defects (D-01 to D-26), each with its fix and retest. All are fixed; D-19 and D-25 are retested only in part, because their trigger depends on timing.

# 4. What I learned

The alert path is only as good as its last step. The alarms published to SNS, but no e-mail could arrive until I confirmed the subscription. I treat the confirmed subscription as part of the platform, and `verify.sh` checks it on every run.

I also learned that cost control needs more than a budget. The budget counts the whole account, so CS2 pushed it over the limit before CS3 had a single resource. Without cost-allocation tags I split the costs by date. My advice is to ask the account owner to activate the `Case` and `Project` tags, so the next report splits costs by case.

# Sources

Amazon Web Services. (2026). *AWS price list (eu-central-1), effective 1 November 2026* [Data set]. https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/index.json

Amazon Web Services. (n.d.-a). *What is Amazon CloudWatch Logs?* Amazon CloudWatch Logs User Guide. https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/WhatIsCloudWatchLogs.html

Amazon Web Services. (n.d.-b). *Managing your costs with AWS Budgets*. AWS Cost Management User Guide. https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html

European Parliament and Council of the European Union. (2016). *Regulation (EU) 2016/679 (General Data Protection Regulation)*. Official Journal of the European Union, L 119. https://eur-lex.europa.eu/eli/reg/2016/679/oj

Fluent Bit. (n.d.). *Fluent Bit documentation*. https://docs.fluentbit.io/

Prometheus Authors. (n.d.). *Prometheus documentation*. https://prometheus.io/docs/
