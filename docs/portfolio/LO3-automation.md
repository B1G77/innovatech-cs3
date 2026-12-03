---
title: LO3 Enhanced Automation: Evidence
subtitle: Innovatech Case Study 3 · infrastructure as code, configuration management, lifecycle workflows and pipelines
author: Gonçalo Barradas
org: Fontys ICT
date: 2 December 2026
footer: Gonçalo Barradas
code_font: Arial
text_color: black
---

# About this evidence

**Purpose.** This document shows how I automated the employee lifecycle at Innovatech and the platform under it. Terraform builds the AWS side and the management VM in the office. Systems Manager configures every office machine: Ansible on the servers and the Ubuntu desktops, and a PowerShell baseline on the Windows desktops. Two Step Functions workflows run onboarding and offboarding, and GitHub Actions tests every change and builds the portal image. The main proof is an onboarding without any manual step: HR sends one request in the portal, and 7 minutes 32 seconds later the employee has an account, a hardened desktop and access to it.

**Learning outcome.** *After conducting methodical research, you are, based on the applicable standards, able to analyze the requirements of a large SME and orchestrate the deployment of an infrastructure, applications, and business processes using coding, tooling and version control.*

**How it was produced.** I wrote everything as code in one Git repository and read every Terraform plan before I applied it. I recorded each test in the test plan, with its evidence. I used AI to complement my code and text, reviewed everything it produced myself, and the AI usage log records each session.

| Part | What it shows | Result |
|---|---|---|
| 3.1 | From a code change to production | Every change runs 115 unit tests, and production gets the same image only after acceptance passes |
| 3.2 | Configuration through Systems Manager | Desktops stay in quarantine until their settings pass, and apps outside the role are removed |
| 3.3 | Building and removing desktops from mgmt01 | One desktop per employee, and every work-file archive matched its checksum |
| 3.4 | Onboarding time | From the HR request to an active account in 7 min 32 s, against a target of 30 minutes |
| 3.5 | A failed workflow and its retry | Both retries completed once, without duplicates |
| 3.6 | Rebuild from code | All employee records survived a full rebuild of the cluster |

# 1. Research and analysis

Five requirements drive this learning outcome. Accounts, access and applications must be provisioned automatically and leave an audit trail. Devices must be enrolled and hardened before they get access. Each role gets a fixed set of applications. Every release goes to an acceptance environment before production. And everything is code in Git, so one script can rebuild it. The target for one onboarding is under 30 minutes.

| Question | Options I compared | Choice | Why |
|---|---|---|---|
| Lifecycle engine | Step Functions alone, or Step Functions with a GitHub runner in the office | Step Functions: one workflow for onboarding and one for offboarding | Every run keeps a visible record of each step. Systems Manager already reaches the office, so no runner is needed |
| Where the desktop build runs | From AWS, or from a management VM in the office | A script on mgmt01, started through Systems Manager | AWS cannot reach vCenter. VMware Tools sets up the new desktop, so mgmt01 needs no network path to it |
| Configuration and app rules | Ansible over SSH, or Systems Manager running Ansible on each machine | One playbook, with one schedule per machine type and per role | The desktops have no SSH. The desktop schedules run every 30 minutes and remove apps the role may not have |
| Waiting for slow steps | A function that waits, or a wait step that checks every 60 seconds | A wait step with a short check | Each loop shows in the run history, and Lambda bills only the seconds of each check |
| Failures | Start again by hand, or retry and catch errors in the workflow | Automatic retries for short errors, then a clear failure record | HR sees which step failed and can retry from the portal |
| Pipeline access to AWS | AWS keys stored in GitHub, or a role that GitHub signs in to | A role that may only push the portal image | No AWS key is stored in GitHub |

# 2. Advice and design

I split the Terraform code in two groups. Seven parts stay between working sessions: the network, the database, the image registry with the secrets, the roles for people, logging with the edge, the workflows, and the office management. One part exists only during a session: the cluster with its NAT gateway. The deploy script builds it and the destroy script removes it. Terraform keeps the state of each part in S3, with a lock so two runs cannot change the same part at once.

A push to the main branch starts the test pipeline: the unit tests, a format and validity check of every Terraform part, and then the portal image, stored in ECR under the commit ID. The deploy script then sets up identity, the portal, monitoring, the desktop gateway and the workflows, and the check script tests the result. For the lifecycle, HR saves a request in the portal. Within a minute a poller starts the matching workflow, which calls Keycloak, Guacamole, mgmt01 and fw01. Each run gets its name from the employee and the request time, so the poller never starts the same request twice.

![Logical architecture: the lifecycle workflow in AWS, mgmt01 and the workstations in the Fontys netlab](../diagrams/architecture.png)

# 3. Realization and tests

## 3.1 From a code change to production

**What I did.** The pipeline has three jobs. The first runs the unit tests of the portal and of the workflow functions. The second checks every Terraform part without AWS access, so pull requests can run it too. The third builds the portal image on every branch, but pushes it to the registry only from the main branch. Every external action in the pipeline is pinned to a fixed version. To release, the deploy script first puts the image in the acceptance namespace and checks its health page. Only then does it roll out the exact same image to production.

![The portal images in ECR, each tagged with the commit that built it](img/lo3-ecr-images.png)

**What it proves.** The pipeline passed all 66 portal tests and all 49 workflow tests. In the test phase, acceptance and production ran the same image, and production rolled out only after the acceptance check passed. Test and production run the same bytes, even when the latest tag moves.

**Found during the test.** That run used the latest tag instead of the commit tag. The production health check failed once while the new pods started, and the next try passed.

## 3.2 Configuration through Systems Manager

**What I did.** One Ansible playbook covers every office machine, taken over from Case Study 2. Terraform packs the playbook and uploads it with a fingerprint in its name, so a changed playbook runs again on every machine. Systems Manager runs it on the machine itself. The firewall, the servers and mgmt01 run it every week. The Ubuntu desktops run it every 30 minutes, and each desktop gets the schedule of its role through its tags. The Windows desktops of HR and Finance get a PowerShell baseline on the same 30-minute schedule.

![State Manager: one schedule per machine type and per role, all successful](img/lo3-state-manager.png)

**What it proves.** The workflow kept two new desktops in quarantine while their first security run failed, and released each one only when all its schedules reported success. On a Finance desktop, one run removed two tools that I had installed by hand and that Finance may not have, and it kept LibreOffice Calc and GnuCash.

**Found during the test.** The first run on a new desktop failed because the first-boot updates held the package lock. The package manager now waits up to 10 minutes. Systems Manager once started two runs five seconds apart, so the playbook now runs one at a time.

## 3.3 Building and removing desktops from mgmt01

**What I did.** The workflow starts a script on mgmt01 through Systems Manager. To create a desktop, the script clones the template of the role into the Workstations folder in vSphere and gives the desktop a fixed address based on the employee number. Through VMware Tools it creates a local account and installs the Systems Manager agent. It then tags the desktop with the role and stores the login in Secrets Manager. HR and Finance get Windows 10, which vCenter names and addresses before the first start. Developer and IT Admin get Ubuntu.

To remove a desktop, the script packs the employee's work files, encrypts them and sends them to srv01, which keeps them read-only for 90 days. Then it takes a snapshot, powers the desktop off and renames it as archived. If the archive fails, the removal stops. A daily job deletes archived desktops after 3 days.

**What it proves.** Four test employees each got one desktop on their own address and one online node in Systems Manager. Seven offboardings, six of them with a desktop, took 43 to 51 seconds each and left six archives on srv01. The checksum that each workflow recorded matched the one on srv01, and a restore returned the test document unchanged.

**Found during the test.** My account cannot read one of the four ESXi hosts and cannot choose the host. A desktop cloned onto that host could not run commands. The script now checks the host after each clone and clones again, up to six times, because three clones in a row once landed there.

## 3.4 Onboarding in under 30 minutes

**What I did.** I timed onboardings without any manual step, from the HR request to the first open desktop.

![The onboarding runs in Step Functions with their durations: the failed run of employee 39 was retried and succeeded](img/lo3-onboarding-runs.png)

**What it proves.** One Ubuntu employee went from the request to an active account in 7 min 32 s, and to the open desktop in 9 min 11 s. The baseline took most of that time: the clone took about one minute, and the baseline check ran six times before the release. A second employee took 7 min 49 s. The runs of the four final desktops took between 8 and 19 minutes, also when several ran at the same time. The target is under 30 minutes.

## 3.5 A failed workflow and its retry

**What I did.** During one onboarding and one offboarding, I stopped Guacamole on purpose. After the outage I pressed Retry failed workflow for both, as HR.

**What it proves.** The step that creates the desktop connection got an error, retried four times with growing waits and then failed. HR saw the status failed, and the audit log named the step. The retry started a new run, which ended active with one account, one desktop and one connection. The offboarding failed at the step that removes the desktop connection, after the account was already disabled. Its retry ran as an offboarding and completed once, and the desktop was archived.

**Found during the test.** A code review found that a retry of a failed offboarding started an onboarding instead. I fixed it, and this test is the retest.

## 3.6 Rebuild from code

**What I did.** I ran the destroy script and then the deploy script, which took about 13 minutes and ended without errors. Then I compared the employee records before and after.

**What it proves.** All 8 records were the same after the rebuild. The check script passed 77 of 78 checks, and the one failure was an e-mail subscription that I had not confirmed yet. The last full run passed all 81 checks.

# 4. What I learned

Steps that are safe to run twice made failures cheap. The run name, the rule that a resource already removed counts as done, and the check for a finished desktop in the build script let HR retry a failed run from the portal. Three office failures came from the lab: a vCenter host I cannot read, a package lock on a new desktop and two baseline runs at once. For each one I read the log of the step, fixed the cause in code and recorded the problem with its retest.

# Sources

Amazon Web Services. (n.d.). *Choosing between State Manager and Maintenance Windows*. AWS Systems Manager User Guide. https://docs.aws.amazon.com/systems-manager/latest/userguide/state-manager-vs-maintenance-windows.html

Amazon Web Services. (n.d.). *Handling errors in Step Functions workflows*. AWS Step Functions Developer Guide. https://docs.aws.amazon.com/step-functions/latest/dg/concepts-error-handling.html

Amazon Web Services. (n.d.). *StartExecution*. AWS Step Functions API Reference. https://docs.aws.amazon.com/step-functions/latest/apireference/API_StartExecution.html

GitHub. (n.d.). *Configuring OpenID Connect in Amazon Web Services*. GitHub Docs. https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws

VMware. (n.d.). *govc*. govmomi repository, GitHub. https://github.com/vmware/govmomi/tree/main/govc
