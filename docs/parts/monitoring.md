---
title: Innovatech Case Study 3: Monitoring dashboard configuration
subtitle: Metrics, dashboards, alerts and cost control
author: Gonçalo Garcia Queiroz Barradas
date: 30 November 2026
---

I used AI to complement my work on this document, within the amber zone of the Fontys AI policy. I reviewed all of its output myself, and the AI usage log in docs/ai-usage-log.md records each session.

I monitor the health of the platform and the portal, and AWS Budgets alerts me when spending reaches a threshold. It covers REQ-NCA-P3-11 and P3-12, and the requirements FR-18 (dashboards and alerts), FR-19 (cost reporting with budget alerts) and NFR-15 (cost within budget).

Code: `k8s/observability/kube-prometheus-stack-values.yaml`, `k8s/observability/portal-monitoring.yaml` (scrape config and alert rules), `k8s/observability/dashboards/`, `k8s/observability/network-policies.yaml`, `terraform/ops/alerts.tf` (SNS, budget, alarms), `terraform/platform/observability.tf` (load balancer alarms), hook `scripts/deploy.d/40-observability.sh`, checks in `scripts/verify.d/40-ops.sh`.

## 1. Two layers

| Layer | Tool | Watches | Lives |
|---|---|---|---|
| Inside the cluster | Prometheus, Grafana, Alertmanager (kube-prometheus-stack 93.4.1) | nodes, pods, the portal's own metrics | per session, rebuilt by `deploy.sh` |
| Outside the cluster | CloudWatch alarms, AWS Budgets, SNS | load balancer, database, Lambdas, workflows, cost | persistent (`terraform/ops`) |

The outer layer keeps working when the whole cluster is down. It also sends the e-mail.

## 2. Metrics inside the cluster

Prometheus scrapes every 30 seconds and keeps 2 days of data (at most 3 GB) on a 4 GB `local-path` volume on the node disk. The cluster lives for one working session, and a longer history would go when `destroy.sh` removes it. CloudWatch keeps the long-term numbers.

| Source | What it gives |
|---|---|
| node-exporter (on all three nodes) | CPU, memory, disk and network per node |
| kubelet and cAdvisor | CPU and memory per container |
| kube-state-metrics | pod phases, restarts, deployment and DaemonSet status, node conditions |
| API server, CoreDNS | request rates and errors of the control plane and DNS |
| Keycloak (management port 9000, ServiceMonitor `keycloak`) | logins, sessions, JVM memory |
| the portal (`/metrics` on its own port 9100, ServiceMonitor `portal`) | `portal_requests_total{path,status}`, `portal_request_seconds` (histogram), `portal_onboard_requests_total`, `portal_offboard_requests_total` |

k3s runs the controller manager, scheduler, proxy and etcd inside one process and does not expose their metrics, so the values file turns those scrape jobs and their rules off. Left on, they would raise "target down" alerts that mean nothing.

## 3. Dashboards

Grafana runs at `<public_url>/grafana`. The chart's standard Kubernetes dashboards are there, plus two of my own:

**Innovatech: cluster health** (`dashboards/cluster-health.json`)

| Panel | KPI | Good value |
|---|---|---|
| Nodes Ready | Ready nodes | 3 |
| Pods not running | pods in Pending, Failed or Unknown | 0 |
| Restarts in the last hour | container restarts | 0 |
| Scrape targets down | targets Prometheus cannot reach | 0 |
| Firing alerts | active alerts (Watchdog excluded) | 0 |
| Desktop gateway pods | available Guacamole and guacd pods | 2 |
| CPU, memory, root disk per node | use in % | below 80 % |
| CPU and memory per namespace | cores and bytes in use | the basis for the cost split below |

**Innovatech: HR portal** (`dashboards/portal.json`)

| Panel | KPI | Good value |
|---|---|---|
| Portal pods up | pods answering on `/metrics` (port 9100) | 2 or more (NFR-07) |
| Requests per second | traffic | n/a |
| Error rate | share of 5xx answers | below 1 % |
| Latency p95 | 95th percentile response time | below 0.5 s |
| Onboardings, offboardings (24 h) | lifecycle requests from HR | n/a |
| 403 answers per path | refused requests | low; a jump means someone probes or a role is wrong |

### 3.1 Who may log in

Grafana has no login form. The "Sign in" button and each visit without a session go to Keycloak (client `grafana`, authorization code with PKCE), so the Keycloak password policy and TOTP apply. Grafana reads the `groups` claim from the token:

- member of the group `it-admin`: Grafana role Admin;
- anyone else: login refused (`role_attribute_strict`), with no Viewer account as a fallback.

The chart creates a random password for the built-in `admin` account in Secret `kps-grafana`. With the login form off, that account works through `kubectl port-forward` alone, as a break-glass entry when Keycloak is down.

## 4. Alerts

### 4.1 Prometheus rules (`portal-monitoring.yaml`)

| Alert | Fires when | For | Severity |
|---|---|---|---|
| PortalDown | no portal pod in hr-portal answers on `/metrics` | 2 min | critical |
| PortalHighErrorRate | more than 5 % of requests end in 5xx | 5 min | warning |
| PortalSlow | p95 latency above 1 s | 10 min | warning |
| NodeNotReady | a node reports not Ready | 2 min | critical |
| DesktopGatewayDown | Guacamole or guacd has no available pod | 5 min | critical |
| LogShippingDown | Fluent Bit is missing on a node | 10 min | warning |

The chart's default rules (Kubernetes apps, resources, storage, node-exporter, Prometheus itself) are on as well.

Alertmanager shows these alerts in its own page and in Grafana. It sends no e-mail: pods cannot use the node's IAM role, and an SNS access key in the cluster would be a long-lived credential. The e-mail path runs through CloudWatch, which watches the same failures from outside (unhealthy targets, 5xx answers).

### 4.2 CloudWatch alarms → SNS → e-mail

All alarms publish to the SNS topic `innovatech-cs3-alerts`, which sends e-mail to the address given at apply time (`var.alert_email`, never stored in Git). The lifecycle workflows publish their "onboarding finished/failed" messages to the same topic.

| Alarm | Condition | Root |
|---|---|---|
| `innovatech-cs3-alb-unhealthy` | an agent fails the `/healthz` check for 3 minutes | platform |
| `innovatech-cs3-alb-elb_5xx` | the load balancer itself answers more than 10 errors in 5 minutes | platform |
| `innovatech-cs3-alb-target_5xx` | the applications answer more than 10 errors in 5 minutes | platform |
| `innovatech-cs3-rds-cpu` | database CPU above 80 % for 15 minutes | ops |
| `innovatech-cs3-rds-free-storage` | less than 2 GB free | ops |
| `innovatech-cs3-lambda-errors` | any Lambda error in the account | ops |
| `innovatech-cs3-onboard-failed`, `-offboard-failed` | a workflow execution fails | ops |

The load balancer alarms live in the platform root, because their metric names the load balancer, which `deploy.sh` creates new each session. All alarms treat missing data as "not breaching": the database is stopped between sessions and must not alarm then.

## 5. Cost control

### 5.1 Budget

The AWS Budget `innovatech-cs3-monthly` has a limit of 50 USD per month and sends four notices to the SNS topic:

| Notice | Threshold |
|---|---|
| actual spend | 50 % (25 USD) |
| actual spend | 80 % (40 USD) |
| actual spend | 100 % (50 USD) |
| forecast for the month | 100 % |

The forecast notice warns before the account spends the money. The budget covers the whole account without a tag filter. The account belongs to the Fontys organisation, and a member account cannot activate cost-allocation tags (the account gets a deny on `ce:ListCostAllocationTags`). A filter on `Case=cs3` would count nothing. Case Study 2 used the same account until 18 November 2026; from then on the account serves this case only, so the account total is the case's cost. `docs/cost-report.md` splits November by date.

### 5.2 Reporting per service and per environment (FR-19)

- **Per service**: Cost Explorer, grouped by service (EC2, NAT gateway, RDS, CloudFront, CloudWatch).
- **Per environment**: production (`hr-portal`) and acceptance (`hr-test`) share the same nodes, so AWS cannot split their cost. The "CPU and memory per namespace" panels show usage. For the cost estimate I average each namespace's share of the CPU requests and of the memory requests of running pods, then multiply that average by the node cost of the month.
- **Tags**: every resource carries `Project`, `Case` and `ManagedBy` through the provider's default tags. They are ready for cost allocation when the payer account activates them.

### 5.3 What keeps the cost down

| Measure | Effect |
|---|---|
| `scripts/destroy.sh` after every session | removes the nodes, the NAT gateway and the load balancer, the largest hourly costs, and stops the database |
| CloudFront PriceClass_100 | only the cheaper European and North American edge locations |
| Prometheus on the node disk, 2 days | no EBS volume of its own |
| Flow logs REJECT only, journal filtered | small CloudWatch ingestion |
| Retention on every log group | no storage growing forever |

## 6. How to check it

`scripts/verify.sh` runs `scripts/verify.d/40-ops.sh`. Among other things, it checks that: Grafana answers through CloudFront, the Grafana login goes to Keycloak, every Prometheus target is up, the portal target is up, the alert rules are loaded, the budget exists with four notices, and the alert topic has a confirmed e-mail subscription.

To see an alert fire for the demo: scale the portal to zero (`kubectl -n hr-portal scale deploy portal --replicas=0`). After 2 minutes PortalDown fires in Grafana. After 3 minutes the load balancer alarm sends an e-mail. Scale back to 2 and both clear.
