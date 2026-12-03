---
title: "Innovatech Case Study 3: Runbooks"
subtitle: "Common administrative tasks and troubleshooting"
author: Gonçalo Garcia Queiroz Barradas
date: 30 November 2026
---

I used AI to complement my work on this document, within the amber zone of the Fontys AI policy. I reviewed all of its output myself, and the AI usage log in docs/ai-usage-log.md records each session.

Run commands from the repository root. All `aws` and `kubectl` commands below are **manual operator commands**; the scripts they name are in the repository. Replace `<…>` placeholders before you run a command. Use invented employee records for checks.

## R1. Start and end a working session

**When to use.** Start the platform for work or close it for the day.

**Before you start.** Use the project AWS account in `eu-central-1`, with access to its Terraform state. The session scripts expect the persistent roots (network, data, identity, ops, iam, lifecycle, office), their secrets and an ECR portal image to exist.

**Steps**

1. Sign in and confirm the account. The scripts default to profile `Goncalo`.

   ```bash
   export AWS_PROFILE=Goncalo AWS_DEFAULT_REGION=eu-central-1
   aws sso login --profile Goncalo
   aws sts get-caller-identity
   ```

2. Run `scripts/deploy.sh` with `TF_VAR_alert_email` set (the ops root needs it for the CloudFront origin step). Review the `terraform/platform` plan before you enter `yes`. The script starts RDS, builds k3s, applies the schema, points CloudFront at the new ALB and runs the hooks in `scripts/deploy.d/`.
3. Run `scripts/verify.sh`. Record each `FAIL`. Exit code zero means all checks passed. `scripts/verify.d/30-accounts.sh` switches the Keycloak client `verify` on for the account checks and off again, and a check fails if the client stays on. For a direct-grant login by hand (for example a load test), run `scripts/verify-client.sh on` first and `scripts/verify-client.sh off` afterwards.
4. Before you close, check both lifecycle state machines for running executions. Let them finish and save any evidence the cluster holds. Run `scripts/destroy.sh` with `TF_VAR_alert_email` set and review the destroy plan. The hooks in `scripts/destroy.d/` first pause the lifecycle schedules, then point CloudFront back at `origin.invalid`.

**Check.** At start: three Ready nodes, two agents in two zones. At close: no platform ALB, no CS3 instances or NAT gateway, both lifecycle schedules disabled, RDS `stopping` or `stopped`.

**If it fails.** For a node that did not join, read `/var/log/cloud-init-output.log` through Session Manager. If the CloudFront step stops because `terraform/ops` wants more than the origin change, review that plan by hand. After a partial deploy or destroy, account for each hourly resource that remains. RDS starts itself after seven days stopped; during a longer break, check it and stop it again.

## R2. Get cluster access and inspect workloads

**When to use.** Diagnose a workload, recover a dropped tunnel or change replica counts.

**Before you start.** Sign in as in R1. `scripts/kubeconfig.sh` fetches an **admin credential**. Developers use their own certificate and the SSM port forward in `docs/parts/iam.md`; they have `view` in `hr-test` and `hr-portal`.

**Steps**

1. As a platform administrator:

   ```bash
   scripts/kubeconfig.sh
   export KUBECONFIG="$HOME/.kube/innovatech-cs3"
   kubectl get nodes -L topology.kubernetes.io/zone
   ```

   The helper opens a background Session Manager tunnel from `127.0.0.1:6443` to the private k3s server and tests `/readyz`.

2. Inspect pods and events in the namespace before you change anything.

   | Namespace | Workloads |
   |---|---|
   | `hr-test`, `hr-portal` | `deployment/portal` |
   | `identity` | `deployment/keycloak` |
   | `desktop` | `deployment/guacamole`, `deployment/guacd` |
   | `observability` | Grafana, Prometheus, Alertmanager, `daemonset/fluent-bit` |
   | `kube-system` | `deployment/traefik` |

   ```bash
   kubectl -n <namespace> get pods,events
   kubectl -n <namespace> describe pod <pod>
   kubectl -n <namespace> logs <pod> -c <container> --tail=100
   ```

3. Restart a Deployment with `kubectl -n <namespace> rollout restart deployment/<name>` and follow it with `kubectl -n <namespace> rollout status deployment/<name>`. Before a replica change, record the current count; to restore the production portal afterwards, run `kubectl -n hr-portal scale deploy portal --replicas=2`. A restart of a desktop Deployment ends open desktop connections.

4. To take a worker out for maintenance, drain it, do the work, then put it back and spread the portal again:

   ```bash
   kubectl drain <node> --ignore-daemonsets --delete-emptydir-data --timeout=180s
   kubectl uncordon <node>
   for ns in hr-portal hr-test; do kubectl -n $ns rollout restart deployment/portal; done
   ```

   The disruption budgets keep one portal, Keycloak and Traefik pod running during the drain. The scheduler does not move running pods back to the returned node, so without the restart both portal pods stay in one zone (T-FAIL-02).

**Check.** The required replicas are Ready and the service answers on its normal URL.

**If it fails.** For a timeout, check `/tmp/innovatech-cs3-tunnel.log`, local port 6443 and SSO expiry, then rerun `scripts/kubeconfig.sh`. For `Forbidden`, check the context and role. For a restarting container, read `kubectl -n <namespace> logs <pod> -c <container> --previous`.

## R3. Troubleshoot the HR portal

**When to use.** A user reports 502, 403, 503 or a repeated sign-in prompt.

**Before you start.** Record the UTC time, path, HTTP status and environment. Keep cookies, tokens and callback query strings out of incident evidence.

**Steps**

1. Test both environments through the public path.

   ```bash
   URL=$(terraform -chdir=terraform/ops output -raw public_url)
   curl -i "$URL/healthz"
   curl -i "$URL/test/healthz"
   ```

   Both return 200 with `{"status":"ok"}`, which proves the process runs. Acceptance has no database route, so a database-backed request there returns 503 by design.
2. For 502, confirm that a session runs. Compare the CloudFront origin with `terraform -chdir=terraform/platform output -raw alb_dns`; `origin.invalid` or the ALB of a previous session cannot serve. In EC2 Target Groups, `innovatech-cs3-traefik` has two healthy agent targets on port 80, checked at `/healthz`.
3. For 403, look at the path. The ALB blocks `/auth/admin*`, `/auth/realms/master*`, `/metrics*` and `/test/metrics*`. A 403 on `/healthz` points at the `X-Origin-Verify` header: compare the CloudFront configuration with the listener rule, and do not display the value. A 403 on a signed-in action points at the user's role or an employee row that is not `active`.
4. Follow the request inside the cluster (for acceptance, do the same in `hr-test`, plus its `strip-test` middleware):

   ```bash
   kubectl -n kube-system logs deployment/traefik --tail=100
   kubectl -n hr-portal get ingress,svc,endpointslices,pods
   kubectl -n hr-portal logs deployment/portal --tail=100
   scripts/psql.sh "SELECT 1;"
   ```

   For a production 503, check RDS, the `allow-db-egress` policy and the portal's `hr_app` login. `psql.sh` uses the master login, so a working query does not prove the portal password.
5. For a login loop, start a fresh browser session on the HTTPS URL. Check Keycloak, issuer `$URL/auth/realms/innovatech`, client `hr-portal`, redirect URI `$URL/callback` or `$URL/test/callback`, and `X-Forwarded-Proto: https` on the `identity` Ingress. Portal and Keycloak must agree on the client secret.
6. In CloudWatch Logs Insights, on `/innovatech-cs3/containers` and the incident window:

   ```
   fields @timestamp, kubernetes.pod_name, level, msg
   | filter kubernetes.namespace_name = "hr-portal" and level = "error"
   | sort @timestamp desc
   ```

   ```
   fields @timestamp, log
   | filter kubernetes.namespace_name = "identity" and log like /LOGIN_ERROR/
   ```

**Check.** Both health URLs answer; an active test account signs in and reads its own record; the original action works for the right role.

**If it fails.** Record the first failing hop, the target-health reason, the pod event or the masked log line. Go to R7 for an account fault, R8 for RDS, R4 for a release regression.

## R4. Deploy or roll back a portal version

**When to use.** Promote a portal build or recover from a faulty release.

**Before you start.** The `ci` workflow succeeded on a push to `main`, and the commit SHA exists as a tag in ECR repository `innovatech-cs3/portal`. Pull requests build without a push. Record the current production digest and revision.

**Steps**

1. `kubectl -n hr-portal rollout history deployment/portal`; image: `kubectl -n hr-portal get deployment portal -o jsonpath='{.spec.template.spec.containers[0].image}'`.
2. `PORTAL_TAG=<commit-sha> bash scripts/deploy.d/30-portal.sh`. The hook resolves the tag to a digest, refreshes `ecr-pull`, deploys to `hr-test` and checks `/test/healthz`. After that check passes, it deploys the same digest to `hr-portal` and checks `/healthz`.
3. Urgent production rollback: `kubectl -n hr-portal rollout undo deployment/portal --to-revision=<revision>`, then `kubectl -n hr-portal rollout status deployment/portal`. To bring both environments back, rerun step 2 with the good SHA.

**Check.** Both Deployments show the same digest, both health URLs answer, and a signed-in production read works.

**If it fails.** Read `hr-test` events and logs before a retry. After a cluster rebuild there is no rollout history: redeploy a good tag that ECR still holds. `rollout undo` restores the pod template only; check configuration, secrets and schema separately. Pin `PORTAL_TAG` while `latest` points at the faulty build.

## R5. Recover a stuck onboarding or offboarding

**When to use.** A portal row stays `onboarding` or `offboarding`, or shows `failed`.

**Before you start.** Record employee ID, request time and direction. Retry needs HR or IT rights; `/audit` needs IT.

**Steps**

1. Find the request and execution ARN in `/audit`, or with `scripts/psql.sh "SELECT at,action,detail FROM audit_log WHERE employee_id=<id> ORDER BY id;"`.
2. In Step Functions, open `innovatech-cs3-onboard` or `innovatech-cs3-offboard` and match ID and time. Check `dry_run_office` in the input. Its Terraform default is `false` (since 30 November 2026): the workflow clones the workstation, runs the baseline and creates the desktop connection. With `dry_run_office = true` in `terraform/lifecycle`, only identity, status, audit and notices run; review and apply that change before the request.
3. No execution: check the EventBridge rule and Lambda `innovatech-cs3-lifecycle-poller`, the log group `/innovatech-cs3/lambda` and RDS. The poller runs every minute during a session; `scripts/deploy.d/60-lifecycle.sh` enables both schedules.
4. Running: inspect the current wait and SSM command first. `CheckBaseline` polls every minute, 45 times by default. Failed: read the history before `RecordFailure` and match `failed_step` to the audit `step`. Fix the cause, then select **Retry failed workflow** on the row. The portal repeats the workflow that failed (a failed offboarding stays an offboarding) and sets a new `updated_at`, so the retry gets a new execution name.

**Check.** A new execution ARN for the same employee, with the row ending `active` or `offboarded`. For an office run, desktop access is granted or removed.

**If it fails.** An execution that stopped before `RecordFailure` leaves no retry button. Reconcile execution history, audit row, identity, VM and desktop state before another run; after a timeout, an SSM command can still run.

## R6. Manage office workstations and their baseline

**When to use.** Recover an office step, reapply configuration or retire archived disks.

**Before you start.** Check R5 for a running execution. Match employee ID, role, VM and IP. Use Systems Manager Run Command with `AWS-RunShellScript` on the node in `/innovatech/onprem/mgmt01-id` or `/innovatech/onprem/fw01-id`.

**Steps**

1. On `mgmt01`: `sudo /opt/innovatech/workstation.sh create <id> <role>` (roles `hr`, `developer`, `finance`, `it-admin`). The last line is JSON with `vm`, `ip` and `managed_instance_id`. The script refuses an address that another active VM uses.
2. In State Manager, select `innovatech-cs3-ansible-ws-<role>`; it targets tags `Role=workstation` and `AppRole=<role>`. **Apply association now** reapplies it, and the results show per node. Workstation associations also run every 30 minutes; `firewall`, `server` and `mgmt` run weekly.
3. On `fw01`: `sudo /opt/innovatech/quarantine.sh list`. Release an IP only when the role's association exists and **all** the node's associations report `Success`: `sudo /opt/innovatech/quarantine.sh release <ip>`. `sudo /opt/innovatech/quarantine.sh block <ip>` revokes clearance and cuts open connections.
4. Retirement: confirm that desktop access is removed and the IP blocked, then run `sudo /opt/innovatech/workstation.sh destroy <id>` on `mgmt01`. It snapshots the VM, powers it off and renames it to `ws-<id>-archived-YYYYMMDD`, and it refuses to rename a VM that is not off. Before that, it saves the employee's work files on srv01 (R11) and fails if it cannot. The timer `workstation-purge.timer` on `mgmt01` deletes archived VMs after 3 days; `sudo /opt/innovatech/workstation.sh purge <days>` does the same at once for **every** archive older than the cutoff.
5. Lost office registration: from the Mac with netlab access, run `scripts/office/register.sh <vm> <role> <address>`, for example `scripts/office/register.sh mgmt01 mgmt 10.10.20.20`. It deregisters old nodes of that name. For a workstation you register this way, add the `AppRole` tag by hand.

**Check.** The new SSM ID matches `/innovatech/onprem/<vm>-id`; the baseline result and the `cleared` set agree for the IP. After destroy, the archived VM is off and its registration gone.

**If it fails.** Read the Run Command output and check VMware Tools, the `innovatech-cs3/vsphere` secret and the association target tags. If an address is in use or a power state is unclear, keep the VM quarantined and find its owner first.

## R7. Reset an employee login or disable access

**When to use.** Deliver first-login credentials, reset a password or a lost authenticator, or suspend an account.

**Before you start.** Verify the employee's identity and match ID to e-mail. Use an authorised Keycloak administrator and the R2 tunnel.

**Steps**

1. Run `kubectl -n identity port-forward svc/keycloak 8080` and keep it open. Browse to `http://localhost:8080/auth/admin/`, realm `innovatech`, **Users**, the employee.
2. First login: with the platform-admin role, read `innovatech-cs3/initial-password/<id>` in Secrets Manager and hand the temporary password over in person or by phone. The employee changes it and enrols TOTP. Offboarding deletes the secret.
3. Reset: **Credentials**, set a temporary password, deliver it privately. Lost authenticator: delete the OTP credential, add required action **Configure OTP**, end the sessions.
4. Suspension: disable the user and sign out its sessions. For a leaver, also start the offboarding in the portal, so that desktop and workstation access go too.

**Check.** The employee signs in with the new password and TOTP, or a disabled account cannot start a session. Existing access tokens live five minutes.

**If it fails.** Check realm, required actions, authenticator clock and temporary lockout. A public 403 on `/auth/admin/` is expected: administration stays on the internal path.

## R8. Query, back up or recover PostgreSQL

**When to use.** Check HR data, investigate a stopped database or recover from backup.

**Before you start.** Note RDS instance `innovatech-cs3` and the recovery time in UTC. `scripts/psql.sh` runs as the master login (short-lived Secret `hr-portal/db-master`, deleted after each run), needs a live cluster and opens database `hr`.

**Steps**

1. `aws rds describe-db-instances --db-instance-identifier innovatech-cs3 --query 'DBInstances[0].DBInstanceStatus' --output text`. For database-only work on a stopped instance: `aws rds start-db-instance --db-instance-identifier innovatech-cs3`, then `aws rds wait db-instance-available --db-instance-identifier innovatech-cs3`.
2. `scripts/psql.sh "SELECT id, name, status FROM employees;"`. Record an invented row older than the recovery point.
3. In RDS, check the automated backups and the latest restorable time (seven days kept). For a manual recovery point, take a snapshot and wait for `Available`.
4. Restore the snapshot, or a point in time, into a **new instance identifier** with the project subnet group, database security group, encryption and private access. When it shows `Available`, query the recorded row on the **restored endpoint** over TLS.

**Check.** Record recovery point, endpoint, row ID and time to availability. The original instance still serves the portal. Delete the drill instance and temporary snapshot afterwards; `destroy.sh` does not remove them.

**If it fails.** Check the recovery window, endpoint, security group and the restored instance's credentials. There is no automated restore or cutover.

## R9. Investigate monitoring, alerts and spend

**When to use.** A service alarm, a missing notification or a budget notice.

**Before you start.** Grafana access comes from the Keycloak `it-admin` group. Note the alarm time and whether a session ran.

**Steps**

1. Open `<public_url>/grafana`. **Innovatech: cluster health** shows Ready nodes, restarts and missing targets; **Innovatech: HR portal** shows available pods, 5xx rate and p95 latency.
2. Run `kubectl -n observability get prometheusrule innovatech`. Look at `PortalDown` (2 minutes), `PortalHighErrorRate` (5), `PortalSlow` (10), `NodeNotReady`, `DesktopGatewayDown` and `LogShippingDown`, then use R2 or R3.
3. E-mail: check CloudWatch alarm history and the confirmed subscription on SNS topic `innovatech-cs3-alerts`. Alertmanager shows cluster alerts; CloudWatch alarms, lifecycle notices and AWS Budgets publish to SNS.
4. Spend: open Cost Explorer grouped by service. Budget `innovatech-cs3-monthly` is USD 50 a month, with notices at 50, 80 and 100 % actual and 100 % forecast. Budget notices stop nothing: check session resources as in R1.

**Check.** The service recovered, the alert cleared and the subscriber got the notice. `scripts/verify.sh` checks scrape targets, rules, the subscription and the four budget notices.

**If it fails.** Check Grafana's group mapping, Prometheus targets and Fluent Bit. For missing e-mail, check the subscription confirmation and the topic policy. Prometheus history goes with the cluster; earlier sessions are in CloudWatch.

## R10. Rotate secrets and credentials

**When to use.** A credential is exposed, expires or is due for rotation.

**Before you start.** Know each consumer of the secret and plan for interrupted sessions. Secret values, Terraform state, `.env` files, kubeconfigs and TOTP seeds never go into Git, logs or tickets.

| Secret | Holds | Created by | Used by |
|---|---|---|---|
| RDS-managed `rds!db-…` | Database master login | `terraform/data` (RDS manages it) | `scripts/db-master.sh` puts it in `hr-portal/db-master` only while the schema Job, the role Job (hook 20) or `scripts/psql.sh` runs |
| `innovatech-cs3/identity` | Keycloak admin, client secrets (hr-portal, grafana, lifecycle), `hr_app` and Keycloak database passwords, test-account passwords and TOTP seeds | `terraform/identity` (`random_password`) | Deploy hooks 20 and 30, lifecycle Lambdas, `verify.d/30-accounts.sh` |
| `innovatech-cs3/guacamole`, `innovatech-cs3/guacamole-db` | Guacamole admin and database logins | `terraform/ops` | Deploy hook 50, `lifecycle-guacamole` Lambda |
| `innovatech-cs3/vsphere` | vCenter login for mgmt01 | `terraform/office` creates it empty; `scripts/office/put-vsphere-secret.sh` fills it | `workstation.py` on mgmt01 |
| `innovatech-cs3/workstation/ws-<id>` | Local login of one workstation | `workstation.py create` | `lifecycle-guacamole` Lambda (desktop connection) |
| `innovatech-cs3/initial-password/<id>` | First-login password | `lifecycle-keycloak` Lambda | IT admin (R7); deleted at offboarding |

**Steps**

1. **Database master.** Use RDS-managed rotation on the secret from `terraform -chdir=terraform/data output -raw db_secret_arn`. No cluster step follows: each use reads the current value from Secrets Manager. The portal and the lifecycle Lambdas sign in as `hr_app`, so a rotation does not affect them.
2. **Identity and Guacamole values.** Replace the one `random_password` in a reviewed plan, for example `terraform -chdir=terraform/identity apply -replace='random_password.plain["hr_portal_client_secret"]'`. Then rerun the hook that loads it (`scripts/deploy.d/20-identity.sh`, `30-portal.sh` or `50-desktop.sh`). Keycloak reads its realm import only on first start, so also change a client secret or user password in the Keycloak admin console; otherwise the two sides no longer match.
3. **vCenter.** Change the password in vCenter, update `~/.config/claude-secrets/vsphere.env` and run `scripts/office/put-vsphere-secret.sh`.
4. **Workstation login.** Destroy and recreate is the clean path. For a running VM, set a new password inside the VM over the management channel and write the same value to `innovatech-cs3/workstation/ws-<id>`.
5. **CloudFront origin header.** Replace `random_password.origin_verify` in `terraform/ops`, then rerun the platform apply so the ALB rule gets the new value. Requests fail with 403 between the two applies.

**Check.** The consumer works with the new value (portal sign-in, Grafana sign-in, desktop connection, `workstation.sh` run, `/healthz` through CloudFront), and the old value no longer works.

**If it fails.** Roll forward to a new value; do not restore the old one. A secret version that consumers reject is easier to fix than one that leaked. For a test account, rerun `scripts/verify.sh` to confirm the account matrix.

## R11. Restore an offboarded employee's work files

**When to use.** A manager or HR needs a document from an employee who left less than 90 days ago.

**Before you start.** Get the request in writing, with the employee ID and what is needed. You need the admin role: reading `innovatech-cs3/archive-decrypt-key` is logged in CloudTrail.

**Steps**

1. `scripts/archive-files.sh list` shows the archives on srv01 (`ws-<id>-<UTC time>.tar.gz.age`). The offboarding mail and the audit row (`offboard.completed`, field `files`) name the archive and its SHA-256.
2. `SHA256=<hash from the mail> scripts/archive-files.sh restore <archive> <folder>` fetches it over Session Manager, checks it against the SHA-256 that srv01 recorded at arrival and the one in the mail, decrypts it and unpacks the home folder into `<folder>`.
3. Hand over only the requested files, then delete `<folder>`.

**Check.** The script prints "SHA-256 matches"; the files open.

**If it fails.** A mismatch means the copy changed in transit or in the store: do not use it, and check `journalctl -t archive` on srv01. If the offboarding step failed because the archive could not be made, the VM is still there and powered on: fix the cause (VMware Tools, a file in the home folder the employee cannot read, the `innovatech-cs3/archive-upload-key` secret, srv01 reachable from mgmt01) and select **Retry failed workflow**.
