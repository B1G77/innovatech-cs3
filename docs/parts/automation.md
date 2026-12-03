---
title: Innovatech Case Study 3: Lifecycle automation
subtitle: The onboarding and offboarding workflows, step by step
author: Gonçalo Garcia Queiroz Barradas
date: 30 November 2026
---

I used AI to complement my work on this document, within the amber zone of the Fontys AI policy. I reviewed all of its output myself, and the AI usage log in docs/ai-usage-log.md records each session.

I built the lifecycle workflows to implement Architecture Design §8 and the requirements FR-02 to FR-11, FR-13, NFR-11, NFR-12 and NFR-13. An HR request in the portal starts onboarding or offboarding. Onboarding creates the identity and the workstation and grants desktop access. Offboarding disables the identity, removes the access and archives the workstation.

Code: `lambdas/` (Python), `terraform/lifecycle/` (Lambdas, state machines, schedules), hooks `scripts/{deploy,destroy,verify}.d/60-lifecycle.sh`.

## 1. How a request becomes a workflow

The portal holds no AWS credentials. HR writes a row in `employees` with status `onboarding` or `offboarding`, plus an audit row. The **poller** Lambda runs every minute, reads those rows as the database role `hr_app` over TLS, and starts the matching state machine:

| Row status | State machine | Execution name |
|---|---|---|
| `onboarding` | `innovatech-cs3-onboard` | `onboard-<id>-<updated_at as epoch>` |
| `offboarding` | `innovatech-cs3-offboard` | `offboard-<id>-<updated_at as epoch>` |

The execution name makes the poller idempotent. While an execution runs, Step Functions answers a second StartExecution with the same name and input as the same execution. A finished name cannot start again, so the poller logs it and moves on. To try a failed onboarding again, HR presses "Retry onboarding" in the portal (`POST /api/employees/{id}/retry`), which moves the row from `failed` to `onboarding`. HR can also move a failed or active employee to offboarding. Each portal status write sets `updated_at = now()`, so each request gets a new execution name.

The execution input holds the employee id and the test flag only: `{"employee_id": 42, "dry_run_office": false}`. Each Lambda reads the name and e-mail from the database itself, so no personal data lands in the execution history.

## 2. Onboarding, step by step

| Step | What happens | Done by |
|---|---|---|
| Start | Checks that the row still says `onboarding`, writes audit `onboard.started` with the execution ARN | `record` |
| CreateIdentity | Creates the Keycloak user: user name and e-mail = the employee e-mail, enabled, in the group of the role, required actions UPDATE_PASSWORD and CONFIGURE_TOTP. Sets a random temporary password and stores it in Secrets Manager (see First login below). For an existing user, the step enables it and adds it to the group | `keycloak` |
| OfficeSteps | Test mode: with `dry_run_office: true` the workflow jumps to Activate | Choice |
| CreateWorkstation | Runs `workstation.sh create <id> <role>` on mgmt01 through SSM Run Command (timeout 3600 s). A Wait loop checks the command every 60 s | `office` |
| CheckBaseline | The device-posture gate (§6.2): every 60 s, checks that the new `mi-` instance has SSM associations and that all of them report Success. After 45 checks the step fails | `office` |
| ReleaseQuarantine | Runs `quarantine.sh release <ip>` on fw01 and waits for the command to finish | `office` |
| CreateDesktopAccess | Creates the Guacamole user (name = e-mail), the RDP connection `ws-<id>` with the login from `innovatech-cs3/workstation/ws-<id>`, and grants READ on it to that user only | `guacamole` |
| Activate | Sets status `active`, audit `onboard.completed` | `record` |
| NotifyFinished | Publishes "Onboarding finished for employee 42." to the alert topic | Step Functions to SNS |

A Lambda never sleeps while it waits. It sends the command and returns the command id; a Wait state in the state machine does the waiting. You see each loop in the execution graph, and Lambda bills the seconds of each call without the minutes of waiting.

## 3. First login

The realm has no mail server, so Keycloak cannot send an invitation link. CreateIdentity gives each new user a random 24-character temporary password instead and stores it as `{"password": ...}` in the secret `innovatech-cs3/initial-password/<id>`. The secret holds no e-mail; the employee id in its name is enough for IT.

1. An IT admin (role `platform-admin`) reads the secret and hands the password to the new employee in person or by phone.
2. At the first login, Keycloak makes the employee choose a new password and set up TOTP. From then on the stored value is useless.
3. Offboarding deletes the secret. The `keycloak` Lambda may write and delete these secrets but never read them, and the developer and read-only roles cannot read any secret value.

A re-run of CreateIdentity issues a new temporary password only while the user still has the UPDATE_PASSWORD action, so it never resets a password the employee already chose.

## 4. Offboarding, step by step

| Step | What happens | Done by |
|---|---|---|
| Start | Checks that the row still says `offboarding`, audit `offboard.started` | `record` |
| DisableIdentity | Deletes the first-login password secret, disables the Keycloak user and ends all of its sessions. Portal, Guacamole and Grafana logins stop here | `keycloak` |
| OfficeSteps | Test mode skip, as in onboarding | Choice |
| RemoveDesktopAccess | Ends the user's open Guacamole sessions, deletes connection `ws-<id>` and the Guacamole user | `guacamole` |
| BlockWorkstation | Runs `quarantine.sh block <ip>` on fw01. Without a workstation secret no VM exists, so the workflow skips to Finish | `office` |
| DestroyWorkstation | Runs `workstation.sh destroy <id>` on mgmt01: it saves the home folder, encrypted, on srv01 (no archive, no destroy), then snapshots, powers off and archives the VM | `office` |
| KeepArchive | Copies the archive name, size and SHA-256 into `$.files` for the audit row and the mail | Pass |
| Finish | Sets status `offboarded`, audit `offboard.completed` | `record` |
| NotifyFinished | "Offboarding finished for employee 42. Work files: {...}" with the archive name and SHA-256 | SNS |

Access ends at DisableIdentity, at most about one minute after HR submits the request (poller interval plus one Lambda call). Keycloak access tokens live 5 minutes, and the portal checks the employee status on each request, so the 5-minute target of NFR-12 holds. Each step treats "already gone" as done, so you can run an offboarding again after a failure.

## 5. The Lambdas

All six functions share one code package (`lambdas/build.sh` builds `lambdas/.build/lifecycle.zip`). Each has its own IAM role with only the calls it makes.

| Function | Job | AWS permissions besides logs and its network interface |
|---|---|---|
| `poller` | Finds rows to act on, starts executions | Read `innovatech-cs3/identity`; `states:StartExecution` on the two state machines |
| `record` | Status and audit row in one transaction | Read `innovatech-cs3/identity` |
| `keycloak` | Create, disable (and delete for anonymise) Keycloak users through `http://10.50.10.10/auth` with the `lifecycle` client | Read `innovatech-cs3/identity`; create, overwrite and delete `innovatech-cs3/initial-password/*` (no read) |
| `office` | SSM Run Command on mgmt01 and fw01, command status, baseline status | `ssm:GetParameter` on the two instance-id parameters; `ssm:SendCommand` with `AWS-RunShellScript` on managed instances only (never the EC2 cluster nodes); read workstation secrets |
| `guacamole` | Guacamole user (the e-mail in lower case, as Keycloak sends it), connection and permission through `http://10.50.10.10/desktop/api`, logged in as `lifecycle-admin` | Read the identity, Guacamole and workstation secrets |
| `anonymise` | GDPR retention job (below) | Read `innovatech-cs3/identity` |

The state machine role may invoke the four step Lambdas and publish to `innovatech-cs3-alerts`, and nothing else.

The `office` Lambda builds each shell command itself from checked values: the employee id must be a number, the role one of the four roles, and an address must sit in the office network 10.10.10.0/24. Bad input fails before any command leaves.

All Lambdas run in the app subnets with the security group `innovatech-cs3-lambda`. That group allows HTTP to Traefik on the nodes, PostgreSQL to the database, and HTTPS to AWS APIs through the NAT gateway. The database connection checks the RDS certificate against the eu-central-1 CA bundle that ships in the package.

## 6. Failure handling

Each task has a Retry for Lambda service errors and for `TransientError` (network errors and HTTP 5xx from Keycloak or Guacamole): 4 attempts, 5 s apart, doubling. Any other error goes to the Catch, which stores the name of the failed step in the variable `failed_step` and moves to RecordFailure:

1. `record` sets status `failed` and writes audit `onboard.failed` (or `offboard.failed`) with the step name, the error type and the execution ARN.
2. SNS sends "Onboarding failed for employee 42 at step CheckBaseline. See the execution graph in Step Functions."
3. The execution ends in the Fail state.

In the Step Functions console the failed step shows red, followed by RecordFailure. Error messages carry status codes only, never response bodies or command output, because those can contain names or addresses. A failed alert e-mail does not turn a finished onboarding into a failure.

The state machines stop after 2 hours at the latest. A workstation takes 5 to 15 minutes in the usual case, plus the baseline, which stays inside the 30-minute target of NFR-11. The execution time in the console is the measurement.

## 7. Traceability (FR-11, NFR-13)

You can follow one run end to end through three records that point at each other:

- `audit_log`: each step that changes something writes a row with actor `workflow` and the execution ARN in `detail`. The portal writes the HR request row (actor = the HR user).
- Step Functions execution history: input, each state, each retry and error, kept for 90 days.
- CloudTrail: the SSM, Secrets Manager and Step Functions API calls of each Lambda role.

## 8. GDPR anonymisation (FR-13)

The `anonymise` Lambda runs daily at 06:00 UTC and once at each session start. The deploy hook invokes it then, because the database is stopped between sessions. It selects rows with status `offboarded`, `updated_at` older than 30 days (`retention_days`), and an e-mail that does not start with `anonymised-`. For each row it:

1. deletes the disabled Keycloak user, because Keycloak also stores the name and e-mail;
2. replaces the name with `Anonymised` and the e-mail with `anonymised-<id>@invalid` (the `.invalid` domain can never receive mail);
3. writes audit `employee.anonymised`.

Id, department, role and the audit trail stay, so counts and history still work. If Keycloak fails for a row, the Lambda leaves that row unchanged and the next run tries again. The `hr_app` role has no DELETE right, so anonymisation updates rows and never removes them.

## 9. Test mode

The Terraform variable `dry_run_office` sets the value the poller passes to each execution. Its default is `false` since 30 November 2026, when mgmt01, fw01 and Guacamole all worked. With `dry_run_office = true`, both state machines run Start, the Keycloak step, the status change, the audit rows and the alert, and skip the office and Guacamole steps; apply `terraform/lifecycle` after a change. You can also start an execution by hand with either value:

```bash
aws stepfunctions start-execution --name manual-42-$(date +%s) \
  --state-machine-arn "$(terraform -chdir=terraform/lifecycle output -json state_machine_arns | jq -r .onboard)" \
  --input '{"employee_id": 42, "dry_run_office": true}'
```

The Start step refuses a row whose status does not match, so set the row to `onboarding` first (through the portal).

## 10. How to build, deploy and test

| Task | Command |
|---|---|
| Unit tests (no AWS needed) | `python3 -m venv lambdas/.venv && lambdas/.venv/bin/pip install -r lambdas/requirements-dev.txt && lambdas/.venv/bin/python -m pytest -q lambdas/tests` |
| Build the package | `lambdas/build.sh` (same source gives the same zip, so Terraform sees no change) |
| Deploy (once, persistent) | `lambdas/build.sh && terraform -chdir=terraform/lifecycle apply` |
| Session start | `scripts/deploy.d/60-lifecycle.sh`: applies Kubernetes RBAC, enables both schedules, runs anonymise once |
| Session end | `scripts/destroy.d/60-lifecycle.sh`: disables both schedules, warns about running executions |
| Checks | `scripts/verify.sh` runs `verify.d/60-lifecycle.sh`: state machines exist, schedules on, poller ran in the last 10 minutes without errors, RBAC answers |

The tests use invented persons at `innovatech.test` and fake AWS, database and HTTP clients. They cover idempotent execution names, the Keycloak create and disable paths, command validation, the polling and baseline logic, Guacamole create and delete, the anonymisation, and the absence of personal data in errors. `aws stepfunctions validate-state-machine-definition` accepts both rendered state machines.

## 11. Known limits

- The secret `innovatech-cs3/identity` holds several values in one JSON. A Lambda that needs the `hr_app` password can also read the other keys in it. A split of the secret per consumer would close that gap.
- `ssm:SendCommand` covers each on-premises managed instance (`mi-*`), not only mgmt01 and fw01, because the Lambda reads their ids from SSM parameters at run time. The command text is fixed in the code, and the cluster nodes stay out of reach.
- Logs go to the ops log group `/innovatech-cs3/lambda` (14 days). Until the ops root exists, Lambda drops its log lines.
