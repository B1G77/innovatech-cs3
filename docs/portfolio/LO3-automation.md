---
title: LO3 Enhanced Automation: Evidence
subtitle: Innovatech Case Study 3 · infrastructure as code, configuration management, lifecycle workflows and pipelines
author: Gonçalo Garcia Queiroz Barradas (SN 5299543)
date: 2 December 2026
footer: Gonçalo Barradas
code_font: Arial
---

# About this evidence

**Purpose.** This document shows how I automated the employee lifecycle of Innovatech and the platform under it. Terraform builds AWS and the office management VM. Systems Manager configures every office machine: Ansible on the servers and the Ubuntu desktops, a PowerShell baseline on the Windows desktops. Two Step Functions state machines run onboarding and offboarding, and GitHub Actions tests every push and builds the portal image. The main proof is a hands-off onboarding: one HR request in the portal, and 7 minutes 32 seconds later the employee has an account, a baselined workstation and access to it.

**Learning outcome.** *After conducting methodical research, you are, based on the applicable standards, able to analyze the requirements of a large SME and orchestrate the deployment of an infrastructure, applications, and business processes using coding, tooling and version control.*

**How it was produced.** I wrote everything as code in one Git repository and read every Terraform plan before I applied it. I recorded each test in `docs/test-plan.md`, with the evidence in `docs/evidence/2026-11-29-session/`. I used AI as a coding and writing assistant; `docs/ai-usage-log.md` records how.

| ID | What it shows | Requirement | Result |
|---|---|---|---|
| T-UNIT-01, T-UNIT-02 | Unit tests on every push | FR-02, FR-03, FR-09, FR-13 | 66 portal and 49 lifecycle cases pass (CI run 46313425297) |
| T-PORT-05 | Acceptance portal before production | FR-15 | `hr-test` passed its smoke test first; both run the same image digest |
| T-LC-03, T-LC-05 | Ansible through State Manager: baseline gate and role apps | P3-02, P3-03 | Quarantine held until every association reported Success; disallowed apps removed |
| T-LC-02, T-LC-09, T-LC-15 | `workstation.py`: clone, archive work files, archive the VM | P3-01, FR-04, FR-10, FR-21 | One clone per employee; 6 archives with matching SHA-256 |
| T-LC-07 | Onboarding time | NFR-11 | Request to `active` in 7 min 32 s, to the own desktop in 9 min 11 s |
| T-LC-10, T-LC-11 | A failed workflow and its retry from the portal | FR-08, FR-10, FR-11 | Both retries completed once |
| T-FAIL-03 | Destroy the cluster and rebuild it from code | NFR-14, NFR-08 | 8 rows identical; verify 77 PASS, 1 FAIL |

# 1. Research and analysis

Five requirements drive this LO: P3-01 (automated, auditable provisioning of accounts, access and applications), P3-02 (devices enrolled and baselined before access), P3-03 (application deployment policies), FR-15 (each release goes to acceptance first, then to production) and NFR-14 (everything is code in Git, and one script rebuilds it). NFR-11 sets the target: an onboarding completes in under 30 minutes. P3-01 to P3-03 come from the case brief (Fontys ICT, 2026); I derived the FR and NFR requirements from it in `docs/analysis-requirements.md`.

| Question | Options I compared | Choice | Why |
|---|---|---|---|
| Lifecycle engine | Step Functions; Step Functions plus a GitHub runner in the office for the workstation step | Step Functions, one state machine for onboarding and one for offboarding, six Lambdas | Each run is a visible, auditable record of every step. SSM Run Command reaches the office, so no runner or callback tokens are needed |
| Where the workstation build runs | From AWS; on a management VM in the office | `workstation.py` on mgmt01, called through SSM Run Command | AWS cannot reach vCenter. VMware Tools sets up the new VM, so mgmt01 needs no network path to it |
| Configuration and app policy | Ansible over SSH; State Manager runs Ansible (from Case Study 2) | One playbook, one association per node role and per employee role | No SSH on workstations (D-20). The workstation associations run every 30 minutes and remove apps the role may not have (Amazon Web Services, n.d.-a) |
| Waiting for slow steps | A Lambda that sleeps; a Wait state that checks every 60 s | Wait state plus a short Lambda call | Each loop shows in the execution graph, and Lambda bills only the seconds of each call |
| Failure handling | Fail and start again by hand; Retry and Catch in the state machine | Retry for transient errors, Catch to `RecordFailure` | HR sees `failed` and the step name, and retries from the portal (Amazon Web Services, n.d.-b) |
| Pipeline credentials | AWS keys stored in GitHub; an OIDC role | OIDC role `innovatech-cs3-pipeline`, which may only push to the portal repository | No AWS key is stored in GitHub (GitHub, n.d.) |

# 2. Advice and design

- **Persistent roots**, applied by hand and kept between sessions (`scripts/deploy.sh` only updates the CloudFront origin in `ops`): `network` (VPC), `data` (RDS), `identity` (image registry, pipeline role, secrets), `iam` (roles for people), `ops` (logs, alerts, edge), `lifecycle` (Lambdas, state machines, schedules) and `office` (mgmt01, State Manager, Ansible bundle).
- **Per-session root**: `platform` (NAT gateway, k3s server and two agents). `scripts/deploy.sh` applies it and `scripts/destroy.sh` removes it. Terraform keeps each state in S3 as `cs3/<root>.tfstate`, with locking.

A push to `main` runs the `ci` workflow: unit tests, `terraform fmt` and `terraform validate` on every root, then the portal image, pushed to ECR as `<commit sha>` and `latest`. `scripts/deploy.sh` then runs the hooks in `scripts/deploy.d/` (identity, portal, observability, desktop, lifecycle), and `scripts/verify.sh` checks the result. For the lifecycle, HR writes a row in the portal, the poller Lambda starts the matching state machine within a minute, and the Lambdas call Keycloak, Guacamole, mgmt01 and fw01. The execution name `onboard-<id>-<updated_at>` makes the poller safe to run twice (Amazon Web Services, n.d.-c).

![Logical architecture: the lifecycle workflow in AWS, mgmt01 and the workstations in the Fontys netlab](../diagrams/architecture.png)

# 3. Realization and tests

## T-UNIT-01, T-UNIT-02 and T-PORT-05 From a push to production

**What I did.** `.github/workflows/ci.yml` has three jobs. `test` runs pytest in `app/` and `lambdas/`. `terraform` builds the Lambda package and validates every root without a backend, so pull requests need no AWS access. `image` waits for both, builds the image on every branch and pushes it only from `main`. Every action is pinned to a commit SHA. To release, I run `scripts/deploy.d/30-portal.sh`: it resolves the tag to a digest, deploys to `hr-test`, checks `/test/healthz`, and only then deploys the same digest to `hr-portal`.

**What it proves.** CI run 46313425297 passed all 66 portal cases and all 49 lifecycle cases. On 29 November both namespaces ran image `sha256:0ef02ade…`, and production rolled out after the acceptance check passed. Test and production run the same bytes, even when `latest` moves.

**Found during the test.** The run used tag `latest` instead of a commit tag. The production smoke test got one HTTP 502 while the new pods registered; the next try passed.

## T-LC-03 and T-LC-05 Ansible through State Manager

**What I did.** `ansible/site.yml` is one playbook for every office node, taken over from Case Study 2. Terraform zips the `ansible/` folder and uploads it with its hash in the name, so a changed playbook runs on every node again. The document `innovatech-cs3-ApplyAnsible` runs it locally. Firewall, server and mgmt01 run weekly; each Ubuntu workstation association (`innovatech-cs3-ansible-ws-<role>`) runs every 30 minutes and picks its nodes by the tags `Role=workstation`, `AppRole=<role>` and `Platform=linux`. The Windows desktops of HR and Finance get the PowerShell document `innovatech-cs3-WindowsBaseline` on the same 30-minute schedule.

![Developer desktop on Ubuntu: the role tools that Ansible installs, in the dock and as desktop icons](img/desktop-developer-ubuntu.png)

**What it proves.** `CheckBaseline` held ws-15 and ws-16 in quarantine while their baselines failed, and released each VM only when all its associations reported Success. On ws-16, one finance run removed a hand-installed `htop` and `thunderbird` snap and kept Calc and GnuCash.

**Found during the test.** The first baseline of a new VM failed on the apt lock of the first-boot job (D-17); apt now waits up to 600 s. State Manager once started two runs five seconds apart (D-19); version 2 of the document runs them one at a time with `flock`.

## T-LC-02, T-LC-09 and T-LC-15 workstation.py on mgmt01

**What I did.** The state machine calls `workstation.sh` on mgmt01 through SSM Run Command. `create <id> <role>` clones the desktop template into `ws-<id>` in the vSphere folder Workstations, gives it a fixed address from its id, a local account and the SSM agent through VMware Tools with `govc` (VMware, n.d.), tags it with the role and stores the login in Secrets Manager. In the test runs it cloned the Ubuntu Desktop 24.04 template. `destroy <id>` packs the home folder, encrypts it with `age` and hands it to srv01, which keeps it read-only for 90 days. Then it snapshots, powers off and renames the VM `ws-<id>-archived-YYYYMMDD`. An archive error stops the destroy; only a VM whose set-up never stored a login is retired without an archive. On Windows it packs the seven work folders of the profile. A daily timer runs `purge 3` to delete archived VMs after 3 days. Since 2 December, HR and Finance get a Windows 10 desktop, which vCenter's Sysprep customisation names and addresses before the first boot, and Developer and IT Admin keep Ubuntu, the Developer for Docker. The four demo employees, ids 1 to 4, each have their own desktop, ws-1 to ws-4, in the Workstations folder.

![vSphere folder I544337 with the subfolders Network (fw01, mgmt01, srv01) and Workstations](img/vsphere-folders.png)

**What it proves.** Employees 15 to 18 each got one clone on their own address (10.10.10.115 to .118) and one online managed node. In T-LC-15, seven offboardings (six with a VM, 43 to 51 s each) left six archives on srv01, and the SHA-256 that each workflow recorded matched the value srv01 recorded. The restore returned the test document with the same SHA-256.

**Found during the test.** My account cannot read one of the four ESXi hosts, and it may not choose the host. A clone placed there broke the guest commands (D-16). `workstation.py` now checks the host after each clone and clones again, up to six times since three clones of ws-39 landed there in a row on 2 December.

## T-LC-07 Onboarding in under 30 minutes

**What I did.** I timed hands-off onboardings from the HR request to the first open desktop.

![Step Functions: an onboarding execution with every step green, from CreateIdentity to NotifyFinished](img/stepfunctions-onboard.png)

**What it proves.** On 30 November employee 26 (finance) went from request to `active` in 7 min 32 s and to the own desktop in 9 min 11 s. The baseline took most of that time: `CreateWorkstation` took about one minute, and `CheckBaseline` ran six times before the release. Employee 20 took 7 min 49 s to `active`. NFR-11 asks for under 30 minutes.

## T-LC-10 and T-LC-11 A failed workflow and its retry

**What I did.** On 30 November I scaled Guacamole to 0 replicas during the onboarding of employee 21 and the offboarding of employee 16. After the outage I pressed **Retry failed workflow** for both as HR.

![Audit log: onboard.failed names the failed step](img/audit-log.png)

**What it proves.** `CreateDesktopAccess` got HTTP 503, retried four times with doubling waits, and failed. HR saw `failed`, and audit `onboard.failed` named the step. The retry started a new execution, which ended `active` with one identity, one VM (ws-21) and one connection. The offboarding failed at `RemoveDesktopAccess` with the identity already disabled. Its retry ran as an offboarding and completed once, and ws-16 was archived.

**Found during the test.** A code audit on 29 November found that a retry of a failed offboarding started an onboarding (D-01). Commit 9413f6a fixed it, and T-LC-11 is the retest.

## T-FAIL-03 Rebuild from code

**What I did.** On 29 November I ran `scripts/destroy.sh`, then `scripts/deploy.sh` (23:32:54 to 23:45:41 UTC, exit code 0), and compared the employee rows.

**What it proves.** All 8 rows were identical after the rebuild. `verify.sh` gave 77 PASS and 1 FAIL, because the SNS e-mail subscription was not yet confirmed. The last recorded run (`verify-run7.txt`) ended with 81 PASS and exit code 0.

# 4. What I learned

Steps that are safe to run twice made failures cheap. The execution name, the "already gone is done" rule in offboarding and the check for a finished set-up in `workstation.py` let HR retry a failed run from the portal. Three office failures came from the lab environment: a vCenter host I cannot read (D-16), an apt lock on a new VM (D-17) and two baseline runs at once (D-19). For each one I read the step's log, fixed the cause in code, and recorded the defect with its retest.

# Sources

Amazon Web Services. (n.d.-a). *Choosing between State Manager and Maintenance Windows*. AWS Systems Manager User Guide. https://docs.aws.amazon.com/systems-manager/latest/userguide/state-manager-vs-maintenance-windows.html

Amazon Web Services. (n.d.-b). *Handling errors in Step Functions workflows*. AWS Step Functions Developer Guide. https://docs.aws.amazon.com/step-functions/latest/dg/concepts-error-handling.html

Amazon Web Services. (n.d.-c). *StartExecution*. AWS Step Functions API Reference. https://docs.aws.amazon.com/step-functions/latest/apireference/API_StartExecution.html

Fontys ICT. (2026). *Case Study 3: Core assignments, requirements and platform options* [Canvas course pages, course 15952]. Fontys University of Applied Sciences.

GitHub. (n.d.). *Configuring OpenID Connect in Amazon Web Services*. GitHub Docs. https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws

VMware. (n.d.). *govc*. govmomi repository, GitHub. https://github.com/vmware/govmomi/tree/main/govc
