---
title: LO4 Enhanced Manage and Control: Evidence
subtitle: Innovatech Case Study 3 · logging, monitoring, alerts, cost control, runbooks and failure tests for the lifecycle platform
author: Gonçalo Barradas
org: Fontys ICT
date: 2 December 2026
footer: Gonçalo Barradas
code_font: Arial
text_color: black
---

# About this evidence

**Purpose.** This document shows how Innovatech can run and control the new lifecycle platform: central logs with personal data masked, dashboards and alerts that reach a person, a budget with cost reports, runbooks for the daily work, failure tests with measured recovery, and one script that checks the whole platform.

**Learning outcome.** *After conducting methodical research, you are able to advise and design an architecture based on the analyzed requirements of a large SME that considers management aspects and -processes and complies with laws and regulations.*

**How it was produced.** I compared the options for logs, alerts and cost reporting within the limits of the Fontys sandbox. I wrote the logging and monitoring configuration, the cost report, the licensing overview and eleven runbooks. Then I tested the platform with invented test employees and broke parts of it on purpose.

| Part | What it shows | Result |
|---|---|---|
| 4.1 | Central logs, masking and the audit trail | Logs of the cluster and AWS in one place, e-mail addresses masked, every lifecycle run traceable |
| 4.2 | Dashboards | The health of the portal and the cluster on two screens |
| 4.3 | Alerts reach a person | An alarm reached the inbox by e-mail |
| 4.4 | Budget and cost reports | Cost per service and per environment, and nothing expensive left after a session |
| 4.5 | One health check for the platform | 81 automatic checks, all passed |
| 4.6 | Failure and recovery | The platform recovered from five failures I caused on purpose |

# 1. Research and analysis

The case asks for log management for the application, Kubernetes and the cloud, monitoring of health, performance and cost, cost management with reports, and an overview of licences and pay-per-use. GDPR and design for failure apply to all of it. The sandbox set two limits: the cluster lived only during working sessions, and the Fontys account cannot turn on cost-allocation tags.

| Question | Options I compared | Choice | Why |
|---|---|---|---|
| Log store | CloudWatch Logs, or a separate search cluster such as the OpenSearch domain from Case Study 2 | Fluent Bit sends the logs to CloudWatch Logs | The log groups stay when the cluster is removed. Logging costs a few cents a month, while the OpenSearch domain of Case Study 2 cost 10.84 USD in its last days |
| Alert e-mail | Alertmanager with an AWS access key, or CloudWatch alarms that send to SNS | CloudWatch alarms to SNS | An access key in the cluster would be a long-lived secret. CloudWatch also sends alerts when the whole cluster is down |
| Cloud audit trail | My own CloudTrail trail, or the existing Fontys trail | The Fontys trail | A second trail doubles the cost and adds nothing |
| Cost per case | A budget filtered on a case tag, or a budget for the whole account | The whole account, split by date | Fontys blocks the cost-allocation tags, so a tag filter would count nothing |
| Cost per environment | Separate bills, or a share based on what each namespace reserves | An estimate per namespace | Production and acceptance share the same nodes, so AWS cannot split them |

# 2. Advice and design

![Logical architecture: services in AWS, workstations in the Fontys netlab](../diagrams/architecture.png)

**Management processes.**

- *Sessions:* the deploy script builds the cluster and the check script tests it. The destroy script removes the servers, the NAT gateway and the load balancer and stops the database. A runbook describes each step.
- *Alerts:* six Prometheus rules watch the portal, the nodes, the desktop gateway and the log shipping, and eight CloudWatch alarms watch AWS. A runbook gives the first response to each alert.
- *Changes:* every change goes through Git and the pipeline. A new portal image runs in acceptance and passes a health check before production.
- *Incidents:* a failed workflow marks the employee as failed, the audit log names the failed step, and HR presses Retry failed workflow. Runbooks also cover secret rotation and the restore of a leaver's work files.

**Laws and regulations.** I applied the GDPR (European Parliament and Council of the European Union, 2016). Logs can contain employee e-mail addresses, so a filter on each node masks them before they reach AWS. Each log type has its own retention: 14 days for function and network logs, 30 days for containers, nodes and the database, and 90 days for the Kubernetes audit log, because misuse often comes to light late. A scheduled job anonymises the records of leavers after 30 days. The data stays in Frankfurt and in the Fontys netlab; only the CloudFront cache may serve from North America.

**Cost and licensing.** A working session costs about 0.23 USD per hour. Between sessions the platform costs about 1.30 USD per day, and 92 % of that is the VPN. A month with twenty four-hour sessions and the VPN always on comes to about 57 USD, above the 50 USD budget; without the VPN it is about 21 USD. In production, running day and night, I estimate about 270 USD per month, or 310 USD with a NAT gateway in each zone (Amazon Web Services, 2026).

All software in the cluster and on the Ubuntu desktops is free to use, under different licences: Apache 2.0 for k3s, Keycloak, Guacamole, Prometheus and Fluent Bit, and AGPL v3 for Grafana. Terraform uses the Business Source Licence, which allows this use. VMware vSphere needs a commercial licence, which Fontys pays here. The HR and Finance desktops run Windows 10 Education from a Fontys template. Microsoft ended Windows 10 support in October 2025, so Innovatech would move to Windows 11. The commercial alternative, Microsoft 365 Business Premium with Entra ID and Intune, costs 22 USD per user per month with a yearly commitment.

# 3. Realization and tests

## 4.1 Central logs, masking and the audit trail

**What I did.** Fluent Bit runs on all three nodes. It sends the container logs, the node journal and the Kubernetes audit log to CloudWatch, with a retention on every log group. A test pod in the check script writes an invented address to its log, and the check passes only when CloudWatch holds the masked form and no full copy. With the IT test account I also traced one employee from start to end. The audit log shows each step with the HR requester, the workflow, the time and the result, and each run leads to Step Functions and to the matching CloudTrail events.

![The log groups in CloudWatch, each with its own retention](img/lo4-log-groups.png)

![The audit log as IT: who did what, to which employee, and when](img/lo4-audit-log.png)

**What it proves.** An admin finds the logs of the cluster and of AWS in one place. The drop logs of fw01 and the desktops stay on those machines. The masking happens on the node, before a record reaches AWS. Every lifecycle run can be traced from the HR request to the AWS API call, which is the accountability the GDPR asks for. One related leak came up: the portal access log kept the login codes from the sign-in redirects. After the fix, 35 sign-in lines over 24 hours contained none.

## 4.2 Dashboards

**What I did.** I sent 10 users at once to the employee list for 3 minutes: 3,016 requests, all successful, with 95 % answered within 774 ms. Grafana showed the traffic, the status codes, the response times and the health of the nodes, and no Prometheus target was down. Only the it-admin group can open Grafana, through Keycloak with a second factor.

![The HR portal dashboard in Grafana with 10 users at the same time](../evidence/2026-11-29-session/T-MON-03-innovatech-portal.png)

![The cluster health dashboard: three nodes ready, no pod down and no alert firing](img/lo4-grafana-cluster.png)

**What it proves.** An operator sees the health of the portal and of the cluster on two screens. During the test Grafana itself ran out of memory and answered with errors. I raised its memory limit from 256 to 768 MiB, and it now settles at about 320 MiB.

## 4.3 Alerts reach a person

**What I did.** I scaled the production portal to zero. The PortalDown alert became pending after about 1 minute and fired after about 3 minutes. When I scaled back to two pods, it cleared 30 seconds later. I also forced the CloudWatch alarm for unhealthy load balancer targets.

![The eight CloudWatch alarms, all back in the OK state](img/lo4-alarms.png)

**What it proves.** SNS delivered the alarm, and the e-mail arrived in the inbox. The CloudWatch path does not depend on the cluster, so it also works when the cluster is down. The first e-mail test could not run, because I had not confirmed the e-mail subscription yet. The check script now tests for a confirmed subscription on every run.

## 4.4 Budget and cost reports

**What I did.** The monthly budget is 50 USD, with notices at 50, 80 and 100 % of the actual spend and at 100 % of the forecast, all sent to the same SNS topic. In Cost Explorer the charges per service added up to the account total. In the period when only Case Study 3 ran, the account cost 2.57 USD. Based on the CPU and memory each namespace reserves, production and acceptance each take about 7.2 % of the node cost, and monitoring alone about 39 %. After the destroy script, no servers, NAT gateway, load balancer or public address were left, and the database was stopped 6 minutes after the destroy started.

![The budget in the final month: 15.61 USD spent, and a forecast above 50 USD because the platform now runs day and night until delivery](img/lo4-budget.png)

![Cost per service in the final month: the servers and the network make up most of the 15.61 USD](img/lo4-cost-per-service.png)

**What it proves.** Cost is visible per service and per environment, and a session leaves only the permanent parts running: the VPN and the stopped database cost about 1.30 USD per day. One part is still open: the account spend of 103.51 USD went over the budget because of Case Study 2, which ran in the same account before Case Study 3. The destroy test also found a gap: CloudFront kept pointing at the deleted load balancer, and the destroy script now resets it.

## 4.5 One health check for the platform

**What I did.** The check script tests the nodes, the network rules, 29 access decisions, the edge, the logs and the masking, Grafana, Prometheus, the budget, the desktop gateway, the workflow schedules and the cluster roles. I saved seven runs. The first had 75 passes and 3 failures, and the last passed all 81 checks after two security fixes. The demo starts only when the script ends with 81 passes.

**What it proves.** One command tells an operator whether the platform is healthy. Some fixes added their own check, for example that no database master login is left in the cluster, so those faults cannot come back unnoticed.

## 4.6 Failure and recovery

| Failure I caused | What happened |
|---|---|
| One portal pod deleted | 348 of 349 requests succeeded, one request in progress failed, and the new pod was ready within 80 seconds |
| One worker node drained | All 932 requests and all 9 sign-ins succeeded, after two fixes |
| The whole cluster destroyed and rebuilt | All 8 employee records were the same afterwards |
| The database restored to a new instance | Restored to the chosen moment in 10 min 6 s, with the test record intact |
| Keycloak restarted | Sign-in was unavailable for about 51 seconds, and existing logins kept working |

**What it proves.** The portal survives the loss of a pod and of a node, and the data survives a rebuild and can be restored. The first two drain tests failed, because Keycloak and Traefik each ran only one copy. Both now run two copies over two zones, with a rule that keeps one running during maintenance. Over the whole test plan, 47 of 50 cases passed and 3 passed in part. I logged 26 problems and fixed all of them; two are retested only in part, because their trigger depends on timing.

# 4. What I learned

The alert path is only as good as its last step. The alarms reached SNS, but no e-mail could arrive until I confirmed the subscription. I now treat that confirmation as part of the platform, and the check script tests it on every run.

Cost control also needs more than a budget. The budget counts the whole account, so Case Study 2 pushed it over the limit before Case Study 3 had a single resource. Without cost-allocation tags I split the costs by date. My advice is to ask the account owner to turn on the Case and Project tags, so the next report splits the costs per case.

# Sources

Amazon Web Services. (2026). *AWS price list (eu-central-1), effective 1 November 2026* [Data set]. https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/index.json

Amazon Web Services. (n.d.). *What is Amazon CloudWatch Logs?* Amazon CloudWatch Logs User Guide. https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/WhatIsCloudWatchLogs.html

Amazon Web Services. (n.d.). *Managing your costs with AWS Budgets*. AWS Cost Management User Guide. https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html

European Parliament and Council of the European Union. (2016). *Regulation (EU) 2016/679 (General Data Protection Regulation)*. Official Journal of the European Union, L 119. https://eur-lex.europa.eu/eli/reg/2016/679/oj

Fluent Bit. (n.d.). *Fluent Bit documentation*. https://docs.fluentbit.io/

Prometheus Authors. (n.d.). *Prometheus documentation*. https://prometheus.io/docs/
