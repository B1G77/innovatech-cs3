---
title: Innovatech Case Study 3: Log management configuration
subtitle: Log collection, parsing, masking and retention
author: Gonçalo Garcia Queiroz Barradas
date: 30 November 2026
---

I used AI to complement my work on this document, within the amber zone of the Fontys AI policy. I reviewed all of its output myself, and the AI usage log in docs/ai-usage-log.md records each session.

This part sets out how the platform collects, cleans, stores and searches its logs. It covers REQ-NCA-P3-05 and the requirements FR-17 (one central, searchable place), NFR-17 (a retention period per log type) and the logging line of NFR-06 (no personal data in logs).

Code: `k8s/observability/fluent-bit.yaml` (pipeline), `k8s/observability/mask-emails.lua` (masking), `k8s/observability/fluent-bit-daemonset.yaml`, `terraform/ops/logs.tf` (log groups, flow logs), `terraform/platform/observability.tf` (write permission), hook `scripts/deploy.d/40-observability.sh`, checks in `scripts/verify.d/40-ops.sh`.

## 1. Where the logs go

I collect the log sources in the table below in Amazon CloudWatch Logs in eu-central-1. The fw01 and workstation drop logs stay in their host journals. The log groups live in the persistent Terraform root `terraform/ops`. `scripts/destroy.sh` removes the cluster each evening, and the logs of that day stay.

| Log group | Source | Retention | Why this period |
|---|---|---|---|
| `/innovatech-cs3/containers` | stdout and stderr of every pod: portal, Keycloak, Guacamole, Traefik, Prometheus and the rest | 30 days | Long enough to investigate an incident someone reports weeks later. Most of what a longer period adds is routine request lines |
| `/innovatech-cs3/nodes` | node journal: `k3s`, `k3s-agent`, the SSM agent | 30 days | Same horizon as the containers these services run. The SSM agent lines show each admin session |
| `/innovatech-cs3/k3s-audit` | Kubernetes API audit log, metadata level | 90 days | A security record: who changed what in the cluster. I keep it longest, because misuse often comes to light late |
| `/innovatech-cs3/lambda` | the lifecycle Lambdas | 14 days | Step Functions history and the `audit_log` table keep the durable record of each onboarding. The function logs only help to debug a recent run |
| `/innovatech-cs3/vpc-flow` | VPC flow logs, rejected traffic only | 14 days | Shows scans and security-group mistakes. For that purpose, recent data is enough |
| `/aws/rds/instance/innovatech-cs3/postgresql` | PostgreSQL log (RDS export) | 30 days | RDS created this group without an expiry; `terraform/ops` imports it to set one |

Account-level logs:

- **CloudTrail**: the Fontys organisation runs the trail `fhict-security-trail` (multi-region) for every account. It records each AWS API call, including the Terraform runs and the Lambda actions. I do not run a second trail: it would double the cost and add nothing. The CloudTrail console's event history shows the last 90 days of management events for this account.
- **Workflow history**: Step Functions keeps each execution with its input, output and the failed step for 90 days.

## 2. Collection: Fluent Bit

Fluent Bit 5.1.5 runs as a DaemonSet in namespace `observability`, one pod per node. It also runs on the server, because the audit log and the k3s journal live there; a toleration lets it past the server's `CriticalAddonsOnly` taint.

The pod uses the host network. That gives it the instance metadata service and, through it, the node's IAM role. Other pods cannot reach the metadata service, because the instances allow one network hop. The node role may call `logs:CreateLogStream`, `logs:PutLogEvents` and `logs:DescribeLogStreams` on the three cluster log groups. It cannot create a group, change a retention period or read a log. The cluster holds no access key.

### 2.1 Sources and parsing

| Input | What it reads | Parsing |
|---|---|---|
| `tail`, tag `kube.*` | `/var/log/containers/*.log` | The built-in `cri` multiline parser splits the containerd line format (time, stream, partial flag) and joins lines that containerd split. The `kubernetes` filter then adds namespace, pod and container names. With `merge_log on`, a JSON log line (the portal logs JSON) becomes separate fields you can search on |
| `tail`, tag `audit` | `/var/log/k3s-audit.log` | JSON parser. The API server writes one JSON event per line |
| `systemd`, tag `node` | the journal in `/var/log/journal` | Fields such as `SYSTEMD_UNIT` and `MESSAGE`. A `grep` filter keeps only the k3s, k3s-agent and SSM agent units |

Fluent Bit stores its read position for each file in `/var/lib/fluent-bit` on the node, so a pod restart neither skips nor repeats lines. It buffers on the node disk (at most 256 MB per log group) and retries a failed send up to ten times with a growing pause, so a CloudWatch outage of up to about an hour loses no logs. It skips its own log file to avoid a loop.

The audit policy (`terraform/platform/files/node.sh.tftpl`) logs at metadata level: user, verb, resource, namespace, source address and result. It does not log request bodies, so a Secret's value cannot end up in the audit log. The policy leaves out leases and the API server's own calls: they make up most of the volume and show nothing about people.

### 2.2 Stream names

| Group | Stream |
|---|---|
| containers | `<namespace>.<pod>.<container>`, for example `hr-portal.portal-7f9c-abcde.portal` |
| nodes, k3s-audit | the node name, for example `ip-10-50-10-10` |

## 3. Masking personal data

The case requires that personal data does not end up in logs (GDPR, NFR-06). Employee e-mail addresses are the realistic risk: the username in Keycloak is the e-mail address, and the portal, Keycloak and Guacamole can all write it into a log line.

The last filter before any output is a Lua script (`mask-emails.lua`). It walks every string in the record, nested fields included, and replaces the part before the `@`:

| In the pod log | In CloudWatch |
|---|---|
| `login ok for test-hr@innovatech.test` | `login ok for ***@innovatech.test` |
| `GET /auth?login_hint=first.last%40innovatech.test` | `GET /auth?login_hint=***%40innovatech.test` |

I keep the domain on purpose. An admin can still tell an internal account from an external one, and the domain identifies no person. The masking happens on the node, before the record leaves the cluster, so the plain address does not reach AWS.

Two checks in `scripts/verify.sh` prove the masking:

1. A probe pod logs a line with an invented address. The check waits until the line shows up in CloudWatch and passes only if the masked form is there and the plain form is not.
2. A sample of the last hour of all three cluster groups (up to 2,000 events each) must contain no plain e-mail address.

The masking covers e-mail addresses only. Names do not appear in log lines: the portal logs employee ids, and the lifecycle workflow passes only the id between its steps.

## 4. VPC flow logs

`terraform/ops` turns on flow logs for the VPC, traffic type REJECT, with 10-minute aggregation, to `/innovatech-cs3/vpc-flow`. Rejected packets show port scans against the load balancer and security-group rules that block traffic they should allow. Accepted traffic would cost far more to ingest and would tell little for three nodes.

## 5. How to search

**CloudWatch Logs Insights** (console: CloudWatch > Logs Insights, choose one or more groups):

```
# errors of the portal in the last hour
fields @timestamp, kubernetes.pod_name, level, msg
| filter kubernetes.namespace_name = "hr-portal" and level = "error"
| sort @timestamp desc

# who deleted something in the cluster
fields @timestamp, user.username, objectRef.resource, objectRef.namespace, objectRef.name
| filter verb = "delete"
| sort @timestamp desc

# failed logins at Keycloak
fields @timestamp, log
| filter kubernetes.namespace_name = "identity" and log like /LOGIN_ERROR/

# rejected traffic by source address
stats count(*) as packets by srcAddr, dstPort
| sort packets desc
| limit 20
```

**From the terminal:**

```
aws logs tail /innovatech-cs3/containers --since 15m --follow --filter-pattern '"hr-portal"'
aws logs filter-log-events --log-group-name /innovatech-cs3/k3s-audit --filter-pattern '{ $.verb = "delete" }'
```

Reading logs needs an AWS IAM permission. The people roles in `terraform/iam` grant it (see `iam.md`). The cluster nodes can write to the groups but cannot read them.

## 6. Cost

CloudWatch charges about 0.63 USD per GB ingested in eu-central-1 and 0.0324 USD per GB-month stored. A working session of a few hours writes tens of megabytes, so logging costs a few cents a month. The flow-log filter (REJECT only) and the journal unit filter keep it there.

## 7. Known limits

- Fluent Bit sees only what pods write to stdout and stderr. An application that logs to a file inside its container does not reach CloudWatch.
- The masking catches e-mail addresses in the usual `local@domain.tld` and URL-encoded forms. An address split over two log lines or written in an unusual encoding would pass through.
- Between the start of a node and the start of the Fluent Bit pod, log lines wait in the files on the node and Fluent Bit reads them when it starts. If the node disappears before that, those lines are lost.
