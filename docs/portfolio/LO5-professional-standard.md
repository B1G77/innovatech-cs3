---
title: LO5 Professional Standard: Evidence
subtitle: Innovatech Case Study 3 · methodical research, professional products and a traceable way of working
author: Gonçalo Garcia Queiroz Barradas (SN 5299543)
date: 2 December 2026
footer: Gonçalo Barradas
code_font: Arial
---

# About this evidence

**Purpose.** This document shows how I worked to a professional standard in Case Study 3: research before design, products written for the Canvas deliverables, version control with checks on every push, care for the security of my own work, honest reporting and open use of AI. The LO1 to LO4 documents hold the technical content; this one covers the way of working.

**Learning outcome.** LO5 Professional Standard (MA-NCA, Bsc.): "Both individually and in teams, you apply a relevant methodological approach used in the professional field to formulate project goals, involve stakeholders, conduct applied research, provide advice, make decisions, and deliver reports. In doing so, you keep in view the relevant ethical, intercultural, and sustainable aspects."

| ID | What it shows | Result |
|---|---|---|
| 5.1 | Methodical research: sandbox probes before the design | EKS denied by the sandbox, so I chose k3s on EC2 on 18 November |
| 5.2 | Version control: small commits, every rule in Git | more than 100 commits from 18 November to 2 December, exported as a Git bundle |
| 5.3 | Quality checks on every push | 66 portal and 49 lifecycle unit tests pass in CI run 46313425297; Terraform format and validate on every root |
| 5.4 | Professional products | 15 deliverables in Canvas order, a start page and a demo guide |
| 5.5 | Honest reporting | 50 test cases: 47 pass, 3 pass in part; 26 defects logged and fixed |
| 5.6 | Transparent use of AI | AI usage log with 15 rows; the other 14 deliverables each state their AI use |

# 1. Methodical research (DOT framework)

I sort my research below by the strategies of the DOT framework (HBO-i, 2018).

| Method | What I did | Example result |
|---|---|---|
| Library | Copied the Canvas pages into `docs/brief/` on 11 November and checked on 16 November that they had not changed. Read the official documentation of k3s, Kubernetes network policies, Amazon RDS and NIST SP 800-207. Had Claude Code check the key facts of a Codex research pass against official documentation | k3s enforces NetworkPolicy by default; the Guacamole OpenID extension only authenticates, so connections come from its database |
| Field | Probed the Fontys sandbox on 11 and 16 November with `scripts/probe-sandbox.sh`. Each call is read-only, a dry run, or points at a resource that does not exist, so the answer shows the permission and the script creates nothing. On 16 November I also checked the Netlab VMs and templates with govc | EKS denied by a service control policy in every region tried; RDS gp3 denied; ALB, NAT gateway, IAM roles, SSM hybrid activation, Secrets Manager and Step Functions allowed. Output in `docs/evidence/raw/` |
| Workshop | Compared four platform options with their pros and cons: k3s on EC2, Kubernetes on Netlab vSphere, GKE or AKS, and Amazon ECS | Decision of 18 November: k3s on EC2, because the sandbox allows it, it keeps the cluster in the same cloud as identity, data, logs and cost, and it has no control-plane fee |
| Lab | Tested the requirements on the deployed system and in CI, including failures I caused on purpose, and ran `scripts/verify.sh` with 81 automatic checks | Test plan with 50 cases; the segmentation test of 18 November found that a new pod is unfiltered for about one second |

The sandbox denies the AWS Pricing API, so I checked every price in the public AWS price list files (effective 1 November 2026) for the cost report and the licensing overview.

I also involved my teacher as a stakeholder. The design meeting of 23 November gave three points: privileges per account type, where user information lives, and the reachability of each account. I answered them in a new section 5.4 of the Architecture Design.

# 2. Professional products

![5.4 · The architecture diagram, drawn from code by scripts/docs/aws_diagrams.py](../diagrams/architecture.png)

| Product | Canvas phase | What it holds |
|---|---|---|
| 01 Analysis and Requirements | 1 | Current process, assumptions, FR and NFR requirements, traceability to P3-01 to P3-13 |
| 02 Architecture Design, with two diagrams | 1 | Platform choice, network, IAM, Zero Trust, GDPR, known gaps |
| 03 to 09: lifecycle automation, identity provider, IAM, edge and desktop access, API, logging, monitoring | 2 to 4 | One document per built part |
| 10 Test Plan and Results | 4 | 50 test cases, the defect log D-01 to D-26 and the evidence file behind each result |
| 11 Security Implementation Report | 4 | Endpoint security, micro-segmentation, remaining risks and a configuration guide |
| 12 Operational Documentation | 4 | Runbooks R1 to R11, from a working session to restoring work files |
| 13 Cost Management Report and 14 Licensing | 4 | Budget, measured spend, cost per session and production estimate |
| 15 AI Usage Log | All | What I asked, what came back and what I did with it |

Each product answers a deliverable of the Canvas assignment (Fontys ICT, 2026a). `scripts/docs/build_pack.sh` builds the delivery folder from the repository: each deliverable as PDF with a Word copy, the diagrams, the raw evidence, and the exported Git repository. A start page maps every Canvas deliverable to its file. I never edit the copy; I change the repository and build again.

The demo guide lists the four demo employees, one per role, the pages to open, and where each requirement shows in the demo. It holds no secrets: `scripts/demo-login.sh` copies each one to the clipboard.

![5.4 · The HR portal with its status counters, as the demo guide shows it](img/portal-hr.png)

# 3. Way of working

## 5.2 Version control

Each commit message says what changed and why. Defect fixes carry the defect ID, for example "D-20: no SSH on workstations, management through Systems Manager only". The repository on GitHub is private. The security configuration guide states the rule I follow: every rule lives in Git, and I change it there, never on the host, because State Manager and the deploy scripts overwrite local edits.

## 5.3 Quality checks on every push

The `ci` workflow runs on every push and pull request. It runs the portal and lifecycle unit tests with pytest, `terraform fmt -check` on all roots and `terraform validate` on every root without a backend (HashiCorp, n.d.), and builds the portal image. Only a push to `main` pushes the image to ECR, tagged with the commit SHA. The actions are pinned to commit SHAs. Against the deployed platform, `scripts/verify.sh` runs 81 checks; on 30 November all 81 passed.

## Security of my own work

- No secrets in Git. `.gitignore` excludes Terraform state and variable files, and `verify.sh` searches the code for password values on every run.
- Secrets live in AWS Secrets Manager (Amazon Web Services, n.d.). The deploy scripts pipe them into Kubernetes Secrets without writing them to disk.
- The CI pipeline has no stored AWS key. It assumes the role `innovatech-cs3-pipeline` through GitHub OIDC (GitHub, n.d.) and may only push to ECR.
- I administer AWS through SSO with MFA and roles with 1-hour sessions, without access keys. The vCenter login sits in a file outside the repository.
- I applied the network root only after reading its plan, and the configuration guide asks the same. The test plan keeps passwords and TOTP codes out of the evidence.
- Defect D-12 removed the last long-lived copy of the RDS master password from the cluster: `scripts/db-master.sh` now creates a short-lived Secret for each use.

## Ethical aspects and cost

Innovatech has no real employees, so I built and tested with invented people only (assumption A1). No personal data goes into AI prompts. A daily job at 06:00 UTC anonymises offboarded records after 30 days (FR-13); for test T-LC-13 I started the job by hand and it changed only the expired record. For cost, the cluster, NAT gateway and ALB exist only during a working session, and the database stops after each one. On 30 November I decided to keep the platform running until the delivery on 2 December.

## 5.5 Honest reporting

![5.5 · Defect D-23 found in the demo rehearsal: the lock screen asks a password the employee never knows](../evidence/2026-11-29-session/D-23-before-lock-screen.png)

![5.5 · Retest of D-23: the desktop stays open after 6 min 10 s without input](../evidence/2026-11-29-session/D-23-after-6min-idle.png)

I report failures next to successes. The test plan counts only the cases I ran: 47 pass, 3 pass in part, and the result column says which part is open. T-COST-01 stays partly passed because the account spend is over the budget through the costs of Case Study 2. All 26 defects are fixed, and I say that D-19 and D-25 are retested only in part, because their trigger depends on timing. The Security Implementation Report lists five risks I accepted, such as the HTTP hop between CloudFront and the ALB, each with its future work. Wrong notes get corrected in the open: the first D-12 note, drafted with AI, said the portal used the master login. On 30 November the check showed it already used the restricted role `hr_app`, and the defect log now says so.

## 5.6 Use of AI

Following the Canvas AI usage page (Fontys ICT, 2026b), I used Claude Code to research, draft code and text, and run tests, and Codex for independent reviews. Every other deliverable opens with a statement of its AI use, and `docs/ai-usage-log.md` has a row per session with the date, the tool, what I asked, what it produced and the zone.

- Codex reviewed the first IaC on 18 November; all six findings were fixed.
- On 29 November Codex audited every requirement against the code, and Claude checked its key claims in the code. The defect log lists D-01 to D-06 as found in that audit. Codex reviewed the fixes again (commits 9413f6a and c6feb57).
- Codex drafted the test plan and Claude corrected it; Codex also ran a style review of the final texts.

I made the decisions: the hybrid AWS and Netlab platform, k3s on EC2, taking over the Case Study 2 office, no domain, workstation management through Systems Manager only (D-20), and no local screen lock (D-23). The last column of several log rows still waits for my own reasons.

# 4. What I learned

Research before design saved me a design that the sandbox would have refused: the probes showed on 11 November that EKS was denied. An independent review adds a second view: the code audit led to eight fixes, six of them in the defect register (D-01 to D-06), among them fw01 accepting SSH from any source (D-04). A demo rehearsal in a browser finds problems that the automatic checks do not see, as D-23 showed. Reporting partial results and correcting my own notes took more effort, and it made the test plan a document someone else can check.

# Sources

Amazon Web Services. (n.d.). *What is AWS Secrets Manager?* AWS Secrets Manager User Guide. https://docs.aws.amazon.com/secretsmanager/latest/userguide/intro.html

Fontys ICT. (2026a). *Case Study 3: Core assignments, requirements and platform options* [Canvas course pages, course 15952]. Fontys University of Applied Sciences.

Fontys ICT. (2026b). *AI usage* [Canvas course page, course 15952]. Fontys University of Applied Sciences.

GitHub. (n.d.). *Configuring OpenID Connect in Amazon Web Services*. GitHub Docs. https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws

HashiCorp. (n.d.). *terraform validate command reference*. Terraform documentation. https://developer.hashicorp.com/terraform/cli/commands/validate

HBO-i. (2018). *DOT framework: ICT research methods*. https://ictresearchmethods.nl
