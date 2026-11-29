---
title: "Innovatech Case Study 3: Test plan and results"
subtitle: "Employee lifecycle, HR portal, workstations and design for failure (Phase 4)"
author: Gonçalo Garcia Queiroz Barradas
date: 30 November 2026
---

Status: plan drafted with AI support (amber zone, logged in `docs/ai-usage-log.md`), reviewed and corrected by me. Results are filled in as each case runs.

## 1. Scope and approach

Phase 4 tests whether HR can onboard and offboard an invented employee without IT operating the portal, whether employees can use the applications assigned to their role, and whether the HR application survives or recovers from the failures in the assignment.

| Level | What counts as evidence |
|---|---|
| Unit tests in CI | The two pytest summaries from the GitHub Actions `ci` workflow for the tested commit: 66 portal cases and 49 lifecycle cases, including parametrised cases. |
| Automated platform checks | The output and exit code of `bash scripts/verify.sh` against the deployed sandbox. It sources `scripts/verify.d/30-accounts.sh`, `40-ops.sh`, `50-desktop.sh` and `60-lifecycle.sh`. Run the wrapper once per platform state and reuse its evidence across cases. |
| Manual and scripted end-to-end tests | An HR request, employee login, application use, access decision or notification observed at its destination. Link observations by employee ID and UTC time. |
| Failure and recovery tests | A working control before the fault, observations during the fault, and a successful functional check after recovery. Record interruption and recovery times. `/healthz` checks the portal process; an authenticated employee read also exercises the database. |

**Environment.** The AWS sandbox in `eu-central-1` and the Fontys netlab office on vSphere. Run repository commands from the root of `main`. Record the commit SHA, deployed portal image digest, date, operator and AWS region. Set `KUBECONFIG=$HOME/.kube/innovatech-cs3`. The public base URL comes from `terraform -chdir=terraform/ops output -raw public_url`; all HTTP paths below are relative to it unless stated otherwise.

**Test data.** `test-hr`, `test-developer`, `test-finance` and `test-it`, each `@innovatech.test`, for repeatable account checks. Keep these four seeded accounts active. Onboard separate invented employees with unique addresses for desktop, failure and offboarding tests. The identity deploy hook seeds employee rows and logins, so verify that a desktop exists before using an account for a desktop test. Use a confirmed SNS test inbox for delivery evidence; the invented addresses receive no mail.

**Entry criteria.** A CI run for the commit. For live tests: AWS SSO access, three Ready k3s nodes, two workers in distinct zones, two Ready `hr-portal` replicas, a working Keycloak login and an available RDS instance. Office: VPN up, vCenter template present, `mgmt01` and `fw01` registered with SSM, test inbox reachable. Check the poller's `DRY_RUN_OFFICE` setting before each lifecycle batch. Change `dry_run_office` in `terraform/lifecycle` only between batches, when no requests are pending, and check the flag in the resulting execution input.

**Run order.** Capture a healthy baseline first. Run the dry-run case, then onboard the real desktop fixtures. Complete the desktop, access and timing observations while the fixtures are active. Use separate runs for deliberate failures so they do not distort the timing results. Run one infrastructure fault at a time. Before destroying the cluster, finish all workflows and capture evidence held on the cluster. Restore the initial configuration after each fault.

**Evidence and verdicts.** Sanitised screenshots, command output and measurements go to `docs/evidence/<date>-<test-id>/`, with test ID, UTC timestamps, expected and observed result, and the employee ID, execution ARN or image digest. Exclude passwords, TOTP seeds and codes, QR codes, cookies, bearer tokens, origin header values, real addresses and raw browser captures. Verdicts: `pass`, `fail` or `blocked` (with the missing prerequisite). A missing observation cannot earn a pass.

**Exit criteria.** Each mandatory case has a verdict and evidence or a documented blocker. Failures are in the defect log, and the original assertion is repeated after each fix. Phase 4 counts as complete when the mandatory lifecycle, user application, portal and recovery cases pass, or the assessor accepts a recorded exception. Temporary users, restored databases, snapshots and fault settings are cleaned up before the session closes.

**Traceability and limits.** The requirement columns use the IDs in `docs/analysis-requirements.md`; its §7 maps them to `REQ-NCA-P3-01` to `REQ-NCA-P3-13`. The acceptance namespace `hr-test` has no database route, so employee transactions run in `hr-portal`. RDS is single-AZ with seven-day backup retention: the restore case tests recovery from backup, and standby failover needs a Multi-AZ test instance.

## 2. Test cases

### T-UNIT. Unit tests in CI

| ID | Requirement(s) | Test | Steps (short) | Expected result | Result | Evidence |
|---|---|---|---|---|---|---|
| T-UNIT-01 | FR-01, FR-09, FR-12, FR-14, NFR-01 | Portal suite | Open the commit's `ci` run, job `test`, pytest step in `app`. To reproduce: `(cd app && python -m pytest -q)`. | All 66 cases pass, including role checks, CSRF, retry direction and access after offboarding. | pass | CI run 46313425297 (job `test`); local 66 passed |
| T-UNIT-02 | FR-02, FR-03, FR-05, FR-07, FR-09, FR-10, FR-11, FR-13 | Lifecycle suite | The next pytest step in `ci`, or `(cd lambdas && python -m pytest -q)`. | All 49 cases pass, including the baseline gate, Guacamole session removal, anonymisation and poller idempotence. | pass | CI run 46313425297 (job `test`); local 49 passed |

### T-PLAT. Automated platform checks

| ID | Requirement(s) | Test | Steps (short) | Expected result | Result | Evidence |
|---|---|---|---|---|---|---|
| T-PLAT-01 | NFR-03, NFR-07 | Node placement and private addresses | Run `bash scripts/verify.sh`; record its exit code and the node, zone and RDS lines. In vCenter check the NIC and address of each fixture VM. | Three Ready nodes, two worker zones, tainted server, no public IP on a CS3 node. RDS private, encrypted and deletion-protected. Fixture VMs on `10.10.10.0/24`. | pass | `docs/evidence/2026-11-29-session/`verify-run2.txt |
| T-PLAT-02 | NFR-02, NFR-03 | NetworkPolicies | Read the wrapper's `default-deny` and paired PostgreSQL probe results, and the desktop policy result from `scripts/verify.d/50-desktop.sh`. | Each non-`kube-*` namespace has `default-deny`. The probe reaches RDS on 5432 from `hr-portal` and gets no response from `hr-test`. A probe error fails the case. `guacd` egress allows RDP only to `10.10.10.0/24:3389`. | pass | `docs/evidence/2026-11-29-session/`verify-run2.txt |
| T-PLAT-03 | FR-02, NFR-08 | Redeploy safeguards and persistence | Check the schema job and `destroy.sh` scope results; link the row comparison from T-FAIL-03. | `db-migrate` completes, the destroy script leaves the data and network roots alone, and T-FAIL-03 shows the same rows and IDs. Pending until T-FAIL-03 has run. | pass: `db-migrate` completed, `destroy.sh` leaves the network and data roots alone, rows survive the rebuild (T-FAIL-03) | `docs/evidence/2026-11-29-session/verify-run4.txt` |
| T-PLAT-04 | FR-17, NFR-17 | Central logs and retention | Read `scripts/verify.d/40-ops.sh` results. In CloudWatch inspect `retentionInDays` for the `/innovatech-cs3/` groups and `/aws/rds/instance/innovatech-cs3/postgresql`. | Fresh container, node and k3s audit events arrive. Retention: 30 days for `containers`, `nodes` and RDS PostgreSQL, 90 for `k3s-audit`, 14 for `lambda` and `vpc-flow`. | pass | `docs/evidence/2026-11-29-session/`verify-run2.txt |
| T-PLAT-05 | FR-14, NFR-01, NFR-04 | Automated account matrix | Read the matrix from `scripts/verify.d/30-accounts.sh` for all four accounts and the no-token row. | All 29 verdicts match. Allowed reads return 200; for authorised writers the empty onboarding request returns 422 and offboarding unknown ID `0` returns 404. Forbidden roles are blocked. No employee changes. | pass | 29/29 verdicts, `docs/evidence/2026-11-29-session/`verify-run2.txt |
| T-PLAT-06 | FR-16, NFR-02 | Lifecycle readiness and platform roles | Read `scripts/verify.d/60-lifecycle.sh` results. Under the admin role run `aws sts get-caller-identity` and, through the SSM tunnel, `kubectl auth can-i '*' '*'`. | Both state machines exist, both schedules are enabled and the poller ran without errors in the last ten minutes. IT has cluster administration. The developer can read portal pods but cannot read Secrets or update deployments. The auditor can list nodes but cannot read Secrets. | pass | `docs/evidence/2026-11-29-session/`verify-run2.txt |

### T-LC. Employee lifecycle and workstations

| ID | Requirement(s) | Test | Steps (short) | Expected result | Result | Evidence |
|---|---|---|---|---|---|---|
| T-LC-01 | FR-01, FR-02, FR-03, FR-08, FR-12 | Onboard with office dry run | With `dry_run_office=true`, sign in as `test-hr`. At `/employees/new` submit an invented name, unique e-mail, department and role. Follow the employee ID in `innovatech-cs3-onboard`. Clean up by offboarding in the same mode. | HR sees `onboarding`, then `active`. `CreateIdentity` creates the enabled Keycloak user in the selected group. `OfficeSteps` goes to `Activate` without a VM, quarantine release or Guacamole connection. The completion notice is published. | pass after fix D-08 | onboarding 7 s, offboarding 1 s execution; `docs/evidence/2026-11-29-session/`T-LC-01-lifecycle-dry-run.txt |
| T-LC-02 | FR-01 to FR-07, FR-12, NFR-18 | Real onboarding by HR | Set `dry_run_office=false`. Give the HR tester invented developer and finance requests and let them submit both without IT guidance. Record the employee IDs. Repeat for HR and IT if those desktops are absent. | Each ID has one Keycloak identity in the right group, one clone `ws-<id>`, one SSM managed node and one own-desktop connection. HR sees the correct role and `active`. Record any help HR needed. | not run | |
| T-LC-03 | FR-05, FR-07, NFR-02 | Baseline gates release | During T-LC-02 watch `CheckBaseline`, the VM's SSM association status and `/opt/innovatech/quarantine.sh list` on `fw01`, before and after `ReleaseQuarantine`. Inspect `/etc/innovatech/compliance` on the VM. | Before success the IP is absent from `cleared` and no desktop is granted. Association `innovatech-cs3-ansible-ws-<role>` exists and all associations report `Success` before release. The file shows the expected `app_role` and `baseline=ok`. `CreateDesktopAccess` follows release. | not run | |
| T-LC-04 | FR-06, FR-14 | Use the applications as each employee | Sign into each role's own desktop. HR opens Writer and Thunderbird. Developer opens VS Code and runs `git --version` and `docker ps`. Finance opens Calc and GnuCash. IT opens `htop` and Remmina and runs `nmap --version` and `tcpdump --version`. Run `id -nG` on each. | Each application starts or returns the expected output as that employee. Only IT belongs to `sudo`; the developer belongs to `docker`. | not run | |
| T-LC-05 | FR-06 | Remove disallowed applications | On each VM compare the managed role packages with `dpkg-query -W` and `snap list`. On a disposable finance VM install `htop` and the `thunderbird` snap through the admin channel, then run the finance association again and repeat the checks. | Each role has only its own packages from the managed list. On the finance VM the baseline removes both seeded packages and keeps Calc and GnuCash. | not run | |
| T-LC-06 | FR-07, FR-14, NFR-01 | Own desktop only | Complete the first-login password change and TOTP enrolment. From each of the four roles open `/desktop/`, open `ws-<own-id>`, then try another fixture's connection link in the same session. | SSO opens Guacamole. Each user reaches their own desktop. The other connection is absent from the list and its direct link opens no session, also for IT (Architecture Design §5.4). | not run | |
| T-LC-07 | FR-04, FR-05, NFR-11 | Onboarding duration | For two fault-free real runs in T-LC-02, record request time, Step Functions start and stop, and the first successful desktop connection. | Each execution takes **less than 30 minutes**, with account, workstation, baseline and desktop grant complete. Report request-to-ready time separately so the poller delay stays visible. | not run | |
| T-LC-08 | FR-09, FR-10, NFR-12 | Offboard and time loss of access | Keep a fixture's portal session, API token and desktop open. As HR select **Offboard** on `/`. Start the clock at `offboard.requested`. Every 5 seconds check the existing session, `GET /api/me`, desktop interaction and reconnect; then fresh login and Keycloak session state. | Keycloak disables the user and ends its sessions. The portal denies protected data, the desktop ends, new login and reconnect fail. The last loss of access occurs **less than 5 minutes** after the request. | not run | |
| T-LC-09 | FR-09, FR-10 | Remove desktop and archive VM | Follow the same ID through `RemoveDesktopAccess`, `BlockWorkstation`, `DestroyWorkstation` and `Finish`. Inspect Guacamole, `fw01`, SSM and vCenter. | Guacamole removes the user and connection, the IP leaves `cleared`, SSM deregisters the node. vCenter holds snapshot `offboarded-YYYYMMDD` and powered-off `ws-<id>-archived-YYYYMMDD`. HR sees `offboarded`. Disk purge is a later operation. | not run | |
| T-LC-10 | FR-02, FR-07, FR-08, FR-11 | Failed onboarding and retry | Scale `kubectl -n desktop scale deployment/guacamole --replicas=0` before a disposable real run reaches `CreateDesktopAccess`. Wait for the failure, restore one replica, then select **Retry failed workflow** on `/`. | HR sees `failed`; audit action `onboard.failed` names `CreateDesktopAccess`. The retry goes to `onboarding`, starts a new execution and ends `active` with one identity, VM and connection. | not run | |
| T-LC-11 | FR-09, FR-10, FR-11, NFR-12 | Failed offboarding retries as offboarding | With another active fixture, repeat the Guacamole outage during offboarding. Wait for `offboard.failed` at `RemoveDesktopAccess`, restore one replica, then retry from the portal. | The retry changes `failed` to `offboarding` and starts `innovatech-cs3-offboard`. The identity stays disabled, no onboarding starts, and removal and archival complete once. | not run | |
| T-LC-12 | FR-08 | HR receives lifecycle e-mail | In the confirmed inbox find the onboarding and offboarding success and failure notices; match each to employee ID and execution time. | Subjects `Onboarding finished`, `Onboarding failed`, `Offboarding finished`, `Offboarding failed`. Failure messages name the failed step. SNS publish success alone leaves delivery unverified. | not run | |
| T-LC-13 | FR-13, NFR-06 | Anonymise after retention | Check `RETENTION_DAYS` (default 30). Take two offboarded disposable IDs; with `scripts/psql.sh` backdate `employees.updated_at` of one ID to one day past retention. Observe the scheduled `innovatech-cs3-lifecycle-anonymise` run. | Only the expired row becomes `Anonymised` with e-mail `anonymised-<id>@invalid`, and its Keycloak user disappears. ID, department, role and history remain, with one `employee.anonymised` event. The recent row keeps its values. | not run | |
| T-LC-14 | FR-11, FR-17, NFR-13 | Trace a request end to end | As `test-it` read `/audit`. For a successful and a failed-and-retried run use `scripts/psql.sh "SELECT at,actor,action,employee_id,detail FROM audit_log WHERE employee_id=<id> ORDER BY id"`. Follow `detail.execution` into Step Functions and match CloudTrail `StartExecution` and `SendCommand` events. | Each run shows the requesting HR user, employee ID, workflow actor, ordered steps, UTC times and outcome. Failures name the step. The retry has its own execution ARN and the same employee ID. | not run | |

### T-PORT. Self-service portal

| ID | Requirement(s) | Test | Steps (short) | Expected result | Result | Evidence |
|---|---|---|---|---|---|---|
| T-PORT-01 | FR-12, FR-14, NFR-04 | Browser login for all roles | In clean browser profiles visit `/login` as each test account, enter password and TOTP, inspect `/`, then log out. | Each user sees their own active record. Logout clears the session; `/` then shows the signed-out page. | pass: all four accounts sign in through the browser flow (password, then OTP form), see their own record; only HR and IT see the employee list; after logout `/` no longer shows the record | `docs/evidence/2026-11-29-session/T-PORT-browser.txt` |
| T-PORT-02 | FR-01, FR-09, FR-12, FR-14 | Architecture §5.4 role matrix | In each session check the employee list, `/employees/new`, `/audit` and `/grafana/login`. Compare with T-PLAT-05 for the API and with T-LC-06 for desktops. | HR and IT list, onboard and offboard. Developer and finance see only their own record and change nothing. Only IT reads the audit log and enters Grafana as Admin. | pass for the portal and Grafana: HR and IT list and open the onboarding form, developer and finance get 403; only IT reads `/audit` and enters Grafana, as Admin. Desktop part waits for T-LC-06 | `docs/evidence/2026-11-29-session/T-PORT-02-role-matrix.txt` |
| T-PORT-03 | NFR-01, FR-01 | CSRF on browser writes | As HR submit a valid invented form to `POST /employees` without `csrf`, then with a wrong value, then with the form's valid token. | Both invalid requests return 400, create no employee and start no workflow. The valid one returns 303 and creates one row. | pass: no token and a wrong token return 400 and create nothing; the valid token creates the employee and starts the dry-run onboarding | `docs/evidence/2026-11-29-session/T-PORT-browser.txt` |
| T-PORT-04 | FR-01, FR-02, NFR-06 | Server-side form validation | With a valid session and token, submit a blank name, a malformed e-mail, a blank department and an unknown role in separate requests, then an existing address. | Invalid input returns 422 and names the field. The duplicate returns 409. Nothing creates a row or starts a workflow. The system assigns ID and status. | pass: blank name, malformed e-mail, blank department and unknown role return 422; an existing address returns 409 | `docs/evidence/2026-11-29-session/T-PORT-browser.txt` |
| T-PORT-05 | FR-15 | Acceptance before promotion | Run `PORTAL_TAG=<commit-sha> bash scripts/deploy.d/30-portal.sh` with an existing ECR tag. Capture rollout order and the image in both namespaces. | `hr-test` becomes Ready and `/test/healthz` returns `{"status":"ok"}` before `hr-portal` rolls out. Both deployments run the same `sha256` digest. | pass: `hr-test` passed its smoke test before `hr-portal` was deployed; both run the same image digest. Run with tag `latest`, not a commit tag | `docs/evidence/2026-11-29-session/T-PORT-05-promotion.txt` |
| T-PORT-06 | FR-18, NFR-02 | Portal metrics | In Prometheus read the `hr-portal` series, load a page, accept an onboarding and an offboarding, and read again after two scrapes. Request public `/metrics`. | `portal_requests_total` and `portal_request_seconds_count` rise; `portal_onboard_requests_total` and `portal_offboard_requests_total` rise per accepted action. The scrape uses port 9100. Public `/metrics` returns 403. | pass: request counters rose (43 to 104), onboard and offboard counters each rose by 1; scrape on port 9100; public `/metrics` 403 | `docs/evidence/2026-11-29-session/T-PORT-06-metrics.txt` |

### T-SEC. Security and segmentation

| ID | Requirement(s) | Test | Steps (short) | Expected result | Result | Evidence |
|---|---|---|---|---|---|---|
| T-SEC-01 | NFR-02, NFR-03 | Private infrastructure | Run `scripts/verify.sh`. Check node and workstation addresses, RDS public access and inbound SSH rules. | Private addresses only. RDS is private. No rule opens SSH to the internet. | pass: nodes and office hosts on private addresses only (10.x, fw01 WAN 192.168.121.10 in the lab), RDS `PubliclyAccessible=False`, no security group allows inbound traffic from 0.0.0.0/0 or ::/0 | `docs/evidence/2026-11-29-session/verify-run3.txt` |
| T-SEC-02 | NFR-02 | Database access by namespace | The paired PostgreSQL probes in `scripts/verify.sh`, same `db-access=true` label, 10 seconds for policy installation. | `hr-portal` reaches RDS on 5432; `hr-test` cannot connect. | pass | `docs/evidence/2026-11-29-session/verify-run3.txt` |
| T-SEC-03 | NFR-02, NFR-03 | SSH to fw01 | Open SSH from the lab VPN, the management VLAN and a workstation. Compare with `ansible/roles/office_firewall/templates/nftables.conf.j2`. | On WAN `ens160` only `192.168.223.0/24` connects; on other interfaces only `10.10.20.0/24`. The workstation connection fails. | pass: lab VPN and management VLAN connect; a workstation and a cluster node over the VPN are refused. A WAN source outside the lab VPN was not available | `docs/evidence/2026-11-29-session/T-SEC-03-fw01-ssh.txt` |
| T-SEC-04 | FR-05, FR-07, NFR-02 | Workstation quarantine | On fw01 run `/opt/innovatech/quarantine.sh list` before and after the baseline and try a desktop connection each time. With a session open, run `quarantine.sh block <ip>` and retry. | The IP starts outside `cleared` and RDP fails. After the baseline, `release` adds it and Guacamole connects. `block` removes it, cuts the session and prevents reconnection. | not run | |
| T-SEC-05 | NFR-02 | Workstation host firewall | On a cleared workstation list the nftables rules. Try RDP from Guacamole, SSH from management, and both from a peer on the same VLAN. | New RDP only from `10.50.10.0/23`, SSH only from `10.10.20.0/24`. Peer connections drop, although they never cross fw01. | not run | |
| T-SEC-06 | NFR-01, NFR-02 | CloudFront and ALB access | Request `/healthz`, `/auth/admin/`, `/auth/realms/master/`, `/metrics` and `/test/metrics` through CloudFront. Compare the live listener rules with `terraform/platform/alb.tf` (do not record the header value). Try the ALB directly. | `/healthz` returns 200. The four internal paths return 403. Requests without the right `X-Origin-Verify` value get the default 403, and the security group drops direct connections. | pass after fix D-11 | `docs/evidence/2026-11-29-session/T-FAIL-PERF-SEC.txt` |
| T-SEC-07 | FR-14, NFR-01, NFR-04 | Privileged sign-in | Check `k8s/identity/realm-innovatech.json`. Start HR and IT sign-ins, stop before the second factor, then complete it. Try `/audit` with each. | A password alone gives no access. After MFA, IT reads the audit page and HR does not. | pass: password alone or a wrong code gives no token; password + TOTP does; HR is refused `/api/audit`, IT reads it. Two failures within 1 s lock the account for 60 s (brute-force protection) | `docs/evidence/2026-11-29-session/T-SEC-07-mfa.txt` |
| T-SEC-08 | FR-16, NFR-02 | Cluster permissions | Run `scripts/verify.sh` and read the role checks from `scripts/verify.d/60-lifecycle.sh`. | The developer reads portal pods but no Secrets and changes no deployment. The auditor lists nodes but reads no Secrets. IT has cluster administration. | pass | `docs/evidence/2026-11-29-session/verify-run3.txt` |

### T-FAIL. Failure and recovery

| ID | Requirement(s) | Test | Steps (short) | Expected result | Result | Evidence |
|---|---|---|---|---|---|---|
| T-FAIL-01 | NFR-07 | Lose one portal pod | Confirm two ready `hr-portal` replicas in different zones. Load a signed-in page in a loop while deleting one pod; track responses and replacement readiness. | The other replica serves every request. The deployment returns to two ready replicas across two zones. | pass | 348/349 requests OK, one in-flight 502, longest gap 0.25 s; replacement Ready in < 80 s; `docs/evidence/2026-11-29-session/T-FAIL-PERF-SEC.txt` |
| T-FAIL-02 | NFR-07 | Drain one worker | Check the disruption budget in `k8s/portal/base/deployment.yaml`. Drain one worker while requesting the page. Uncordon it and check placement. | At least one replica stays ready and serves throughout. Both zones serve again after recovery. | fail (D-10) | 310 OK, 93 × 401 while the only Keycloak pod moved; `docs/evidence/2026-11-29-session/T-FAIL-PERF-SEC.txt` |
| T-FAIL-03 | NFR-08, NFR-14 | Rebuild the cluster | Record an invented employee's ID, status and creation time with `scripts/psql.sh`. Run `scripts/destroy.sh`, then `scripts/deploy.sh`, repeat the query and run `scripts/verify.sh`. | The rebuilt portal reads the same row with all three values unchanged. The schema job completes and the checks pass. | pass: all 8 employee rows identical after destroy and redeploy; verify 77 PASS, 1 FAIL (SNS e-mail not confirmed) | `docs/evidence/2026-11-29-session/T-FAIL-03-rebuild.txt` |
| T-FAIL-04 | NFR-09 | Restore the database | Confirm single-AZ and seven-day backups. Record a test row, then restore a later snapshot or a point in time after the row into a **new instance** and query it on its own endpoint. Delete the restored instance afterwards. | The restored instance contains the row; the original stays intact. Record method, recovery point and time to availability. | pass | restore to 22:20:34Z in 10 min 6 s, row matches; `docs/evidence/2026-11-29-session/T-FAIL-04-restore.txt` |
| T-FAIL-05 | FR-03, FR-14, NFR-01 | Recover Keycloak sign-in | Check the single replica in `k8s/identity/keycloak.yaml`. Restart its pod, try fresh sign-ins during recovery and again after readiness. | New sign-ins may pause during the restart; the portal grants no unauthenticated access. Afterwards the user signs in with the same roles. | pass: sign-in unavailable for about 51 s during the restart; existing tokens kept working and requests without a token stayed 401; afterwards all accounts signed in with their roles | `docs/evidence/2026-11-29-session/T-FAIL-05-keycloak-restart.txt` |

### T-PERF. Performance

| ID | Requirement(s) | Test | Steps (short) | Expected result | Result | Evidence |
|---|---|---|---|---|---|---|
| T-PERF-01 | NFR-10 | Portal page load | Ten concurrent signed-in HR sessions load the employee list through CloudFront for two minutes. Record status, sample count, p95 and maximum. | All requests succeed; p95 page time is under 1 second. | pass | 2,131 requests, all 200, p95 731 ms, p99 868 ms, max 1,240 ms; `docs/evidence/2026-11-29-session/T-FAIL-PERF-SEC.txt` |

Onboarding time (NFR-11) and loss of access (NFR-12) are measured in T-LC-07 and T-LC-08.

### T-MON. Monitoring and logging

| ID | Requirement(s) | Test | Steps (short) | Expected result | Result | Evidence |
|---|---|---|---|---|---|---|
| T-MON-01 | FR-17, NFR-17 | Log delivery and retention | Run `scripts/verify.sh`. Find recent container, node and Kubernetes audit events in CloudWatch; compare retention with `terraform/ops/logs.tf`. | Events are searchable by time and source; retention matches T-PLAT-04. | pass: container, node and k3s audit events within 10 minutes; retention set on every group | `docs/evidence/2026-11-29-session/verify-run3.txt` |
| T-MON-02 | FR-17, NFR-06 | E-mail masking | Run the tagged probe in `scripts/verify.d/40-ops.sh`. Find its event in `/innovatech-cs3/containers`; check `k8s/observability/mask-emails.lua`. | The event shows `***@innovatech.test` and no copy of `test-hr@innovatech.test`. A missing event fails the case. | pass | `docs/evidence/2026-11-29-session/verify-run2.txt` |
| T-MON-03 | FR-18 | Metrics and dashboards | Check Prometheus targets; open the portal and cluster dashboards in Grafana while generating portal requests. | Portal and Keycloak targets are up. Grafana shows the traffic, portal latency and node health. | not run | |
| T-MON-04 | FR-18 | Alert and recovery | Interrupt production portal metrics for over 2 minutes, watch `PortalDown`, restore and check Alertmanager. Separately trigger a CloudWatch test alarm to the confirmed SNS subscriber. | `PortalDown` fires and clears. The subscriber receives the alarm e-mail. | partly: `PortalDown` pending after 1 min, firing in Alertmanager after 3 min, cleared 30 s after the restore. SNS e-mail part blocked (subscription not confirmed) | `docs/evidence/2026-11-29-session/T-MON-04-portaldown.txt` |

### T-COST. Cost control and reporting

| ID | Requirement(s) | Test | Steps (short) | Expected result | Result | Evidence |
|---|---|---|---|---|---|---|
| T-COST-01 | FR-19, NFR-15 | Budget and notices | Inspect `innovatech-cs3-monthly`, its SNS subscription and the month's spend; compare with `terraform/ops/alerts.tf`. | USD 50 monthly budget with notices at 50, 80 and 100 % actual plus 100 % forecast. Subscription confirmed; spend within budget. | blocked: SNS e-mail subscription not yet confirmed | budget with 4 notices: `docs/evidence/2026-11-29-session/`verify-run2.txt |
| T-COST-02 | FR-19 | Report by service and environment | Group the month's Cost Explorer charges by service. Estimate the `hr-portal` and `hr-test` shares of node cost from Grafana CPU and memory over the same period. | Service charges add up to the account total. Namespace figures are labelled as estimates with their sample period; shared costs are shown separately. | not run | |
| T-COST-03 | NFR-15 | End-of-session costs | Run `scripts/destroy.sh`. Check CS3 EC2 instances, the NAT gateway, the ALB and the RDS state. | No nodes, NAT gateway or ALB remain; RDS reaches `stopped`. | pass: no nodes, NAT gateway, ALB or Elastic IP left; RDS `stopped` 6 minutes after the destroy started. Gap found and fixed: CloudFront kept the deleted ALB as origin, now reset by `scripts/destroy.d/70-cloudfront.sh` | `docs/evidence/2026-11-29-session/T-COST-03-session-end.txt` |

## 3. Defects and retest log

| ID | Found in | Description | Fix (commit) | Retest | Status |
|---|---|---|---|---|---|
| D-01 | Code audit, 29 Nov | A retry of a failed offboarding started an onboarding | 9413f6a | T-LC-11 | fixed, retest open |
| D-02 | Code audit | Baseline gate accepted any successful association | 9413f6a | T-LC-03 | fixed, retest open |
| D-03 | Code audit | Two workstations could get the same IP | 9413f6a, c6feb57 | T-LC-02 | fixed, retest open |
| D-04 | Code audit | fw01 accepted SSH from any source | 9413f6a | T-SEC-03 | fixed, retest open |
| D-05 | Code audit | Portal access log kept OIDC callback query strings | 9413f6a | T-MON-02 | fixed, retest open |
| D-06 | Code audit | ALB deny rule had four path values (limit three) | 9413f6a | T-SEC-06 | fixed, retest open |
| D-07 | CI, 29 Nov | Pipeline role trust did not match GitHub's immutable OIDC subject | see Git log | CI image job | fixed, retested: image pushed |
| D-08 | T-LC-01, 29 Nov | `CreateIdentity` got HTTP 401: Keycloak 26.8.2 requires the `kc-admin-api` client scope on Admin API tokens | realm file + live `kcadm.sh` change | T-LC-01 | fixed, retest open |
| D-09 | verify.sh, 29 Nov | Grafana metrics scraped on `/metrics` instead of its sub-path; verify check needed `wget` inside Prometheus | see Git log | T-MON-03 | fixed, retest open |
| D-10 | T-FAIL-02 | Keycloak runs one replica: when its node is drained, sign-in stops and a new portal pod cannot load the signing keys, so valid tokens get 401 for about 2 minutes | open: 2 Keycloak replicas over 2 zones with the shared cache, plus a disruption budget **[recommended, to decide]** | T-FAIL-02 | open |
| D-11 | T-SEC-06 | `/grafana/metrics` reachable from the internet after the scrape-path change | ALB rule 11 | T-SEC-06 | fixed, retested |
| D-12 | T-PORT-03 (found with `scripts/psql.sh`) | RDS rotates its managed master password every 7 days (last at 22:24 UTC on 29 November, during this session). `scripts/deploy.sh` copies the password into the Secret `db-credentials` only at deploy time, so the portal kept working on its open connections but a restarted pod or a new connection would fail | mitigated in the session: `db-credentials` refreshed and the portal restarted (portal and `psql.sh` work again). Permanent fix: a dedicated least-privilege portal database user, since the portal now signs in with the RDS master login **[recommended, to decide]**; alternative: a rotation window outside working hours plus a refresh step | T-PORT-03 | mitigated, open |

## 4. Summary of results

Filled in after execution. Unrun cases count in none of the columns.

| Group | Cases | Pass | Fail | Blocked |
|---|---|---|---|---|
| T-UNIT | 2 | | | |
| T-PLAT | 6 | | | |
| T-LC | 14 | | | |
| T-PORT | 6 | | | |
| T-SEC | 8 | | | |
| T-FAIL | 5 | | | |
| T-PERF | 1 | | | |
| T-MON | 4 | | | |
| T-COST | 3 | | | |
