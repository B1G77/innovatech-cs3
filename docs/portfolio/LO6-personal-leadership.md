---
title: LO6 Personal Leadership: Evidence
subtitle: Innovatech Case Study 3 · feedback record, reflection and personal leadership
author: Gonçalo Garcia Queiroz Barradas (SN 5299543)
date: 2 December 2026
footer: Gonçalo Barradas
code_font: Arial
---

# About this evidence

**Purpose.** This document holds the feedback I received during Case Study 3, what I changed because of it, what I did with my own next steps from Case Study 2, and how I led my own work. I kept the reflection system from Case Study 1 and 2: for each phase, what I planned, what happened, what I decided and what I learned.

**Learning outcome.** LO6 Personal Leadership (MA-NCA, Bsc.): "You are aware of your own strengths and weaknesses, both in the field of ICT and in your personal development. You choose actions in line with your core values to promote your personal growth and develop your learning attitude."

**How it was produced.** The facts come from my session brief, the design spec and its plan, the commit history (18 November to 2 December), the test plan, the cost report and the AI usage log. My reflection per phase is in this document; `docs/reflection.md` is still an outline.

**What I take from the feedback.** The design meeting of 23 November gave me three concrete points, and each one became a table in the Architecture Design and a check I can run. My records hold one teacher meeting for CS3, while my own way of working asked for one teacher contact per week. That gap is my first next step.

# 1. Reflection per phase

## Phase 1 · Analyse and probe (weeks 10 and 11, 11 to 16 November)

- **Planned:** copy the Canvas pages, probe the sandbox before any design, and book a teacher contact on the design in week 10.
- **What happened:** the probe of 11 November showed an explicit deny on EKS in every region I tried, and RDS gp3 was denied too. The extended probe of 16 November allowed the ALB, NAT gateway, Step Functions, SSM hybrid activation and Secrets Manager. The CS2 office VMs had been `ConnectionLost` in Systems Manager since 7 November. My session brief records the week-10 teacher contact as not booked.
- **What I decided:** k3s on EC2 in place of EKS (D4, 18 November), and CS3 takes over the live CS2 office in Netlab (D12).
- **What I learned:** I kept the CS2 habit of probing first, so the platform choice rests on probe output (`docs/evidence/raw/2026-11-11-sandbox-probe.md`) from before the design.

## Phase 2 · Design and foundation (weeks 11 and 12, 18 to 23 November)

- **Planned:** the Analysis & Requirements Document, the Architecture Design Document, the IaC foundation and the design meeting with Toon.
- **What happened:** the first commit on 18 November held both documents, the diagrams and Terraform for the network, the database and the k3s cluster. 11 of 11 checks passed, and a test row survived a destroy and a redeploy. The segmentation test first gave a false ALLOWED: a new pod is unfiltered for about one second. An SSO session expired during an apply and left an orphan database subnet group, which I imported. The design meeting took place on 23 November.
- **What I decided:** no flavor assignment (D1, 18 November), so all time goes to the core assignment, with Flavor A written down as a fallback of about 1.5 days. I destroyed the CS2 AWS stack on 18 November and stop the database between sessions, for cost.
- **What I learned:** the false ALLOWED pointed to a real gap. I recorded it, and the one-second gap is now an accepted risk in the Security Implementation Report §8, with a different CNI as future work.

![Architecture design: the AWS platform and the Netlab office](../diagrams/architecture.png)

## Phase 3 · Build (week 12, 28 and 29 November)

- **Planned:** the design spec put lifecycle automation and IAM on 21 to 25 November, and the portal, operations and testing on 26 to 29 November.
- **What happened:** the build ran in one overnight session on 28 and 29 November. Claude Code worked as lead with three teammate sessions, with my permission for applies, Netlab changes, commits and pushes. A requirements audit against the code then found defects before the first integrated deploy.
- **What I decided:** fix the audit defects before the first full deploy. Eight were fixed and reviewed again (commits 9413f6a, c6feb57).
- **What I learned:** the plan slipped by several days, and the dated plan in the spec made that visible.

## Phase 4 · Test and fix (weeks 12 and 13, 29 and 30 November)

- **Planned:** run the test plan, then draft the Security Implementation Report and the cost report.
- **What happened:** of 50 test cases, 47 pass and 3 pass in part; none fail. I found 26 defects and fixed all of them; D-19 and D-25 are retested only in part. The dry-run onboarding (T-LC-01) passed, but the real onboarding of four employees on real VMs found D-14 to D-18. After the fixes, onboarding took 7 min 32 s from request to `active` and 9 min 11 s to the own desktop (T-LC-07). Offboarding removed the last access after 80 s (T-LC-08). The demo rehearsal found D-23: an idle desktop locked the employee out.
- **What I decided:** no local screen lock, because the Keycloak login with MFA and the Guacamole session protect the desktop (D-23). Of the security risks, I picked two to fix on 30 November: no SSH from workstations to the servers, and the Keycloak client `verify` off outside tests. On 30 November I decided to keep the platform running 24/7 until the delivery.
- **What I learned:** T-LC-01 ran with `dry_run_office=true`, so it never built a VM. Only the real run on Netlab showed the faults in the workstation build.

![D-23 retest: the desktop stays open after 6 minutes without input](../evidence/2026-11-29-session/D-23-after-6min-idle.png)

## Phase 5 · Demo readiness and delivery (week 13, 1 and 2 December)

- **Planned:** the presentation, the individual reflection and the Portflow upload.
- **What happened:** the HR portal got status counters, a plain-words status column and a confirmation page before offboarding. Offboarding now keeps the employee's work files in an encrypted archive on srv01 for 90 days (FR-21, T-LC-15). The vSphere folder I544337 now has two subfolders: Network (fw01, mgmt01, srv01) and Workstations. On 2 December I asked for Windows 10 desktops for the office roles: HR on ws-1 and Finance on ws-3. Developer keeps Ubuntu on ws-2 for Docker, and IT Admin keeps Ubuntu on ws-4. The Ubuntu desktops show the role tools in the dock and as desktop icons.
- **What I decided:** four demo employees only, one per role, with ids 1 to 4 and accounts named after the role (`hr@`, `developer@`, `finance@`, `it@innovatech.test`).
- **What I learned:** a change on the delivery day falls under my own CS2 next step to repeat the tests after every big change, so the role desktops need T-LC-04 and T-LC-06 again before the demo.

![HR portal with the status counters](img/portal-hr.png)

![HR desktop on Windows 10 (ws-1)](img/desktop-hr-windows.png) <!--VERIFY-->

# 2. Feedback record

| When | Source | Feedback | What I changed | Evidence |
|---|---|---|---|---|
| Before CS3 | Week-5 rubric (CS2) | LO1 to LO4 "Undefined" because work was not shown or explained; FeedPulse low-engagement warning | CS3 plan built on small steps I can explain, evidence captured during the work, and one teacher contact per week. Toon agreed to two or three meetings for CS3 | Design spec §1; session brief §5 |
| 23 Nov | Design meeting, Toon, point 1 | Different privileges per account type (IT, HR, ...) | A privilege matrix per account type: portal, desktop, apps, `sudo`, MFA, Grafana, AWS, Kubernetes, vCenter. MFA made the same for every account | Architecture Design §5.4; commit 55ec83e |
| 23 Nov | Design meeting, Toon, point 2 | Is user information in a database or local? | A table "Where user information lives": central in Keycloak and the `hr` database on RDS; the one local account per workstation is used by Guacamole for the desktop, and by mgmt01 to archive the work files at offboarding | Architecture Design §5.4 |
| 23 Nov | Design meeting, Toon, point 3 | Show the privileges and reachability of each account type | A reachability matrix per port. On 27 November I decided that IT admins reach only their own desktop. One test account per type and a `verify.sh` check per row | Architecture Design §5.4; commits d4363fe, 7d8a87d |
| 2 Dec | Review, Toon | Missing central identity component: the setup creates only local accounts on the workstations. Connect a Keycloak-based identity service to the management VM and revise the architecture diagram | Revised design: Keycloak writes employees to a central directory dc01 (Samba AD) through LDAP federation, and mgmt01 joins each workstation to the domain. Diagram updated, build order written down; not built yet. Follow-up meeting on 3 December | Architecture Design §5.5; commit dac8d23 |

# 3. What I carried over from Case Study 2

| CS2 next step | What I did in CS3 | Result |
|---|---|---|
| Ask for feedback during the case, one FeedPulse entry per week | Wrote "one teacher contact per week, logged in FeedPulse the same day" into my way of working; held the design meeting on 23 November | Partly: the week-10 contact was not booked |
| Deploy only through the pipeline | GitHub Actions runs the tests and `terraform validate` on every push, and only `main` pushes the portal image to ECR; the pipeline role trusts only `main` (commit 5c60aae) | Partly: `terraform apply` still runs from my laptop, through `scripts/deploy.sh` and by hand for the persistent roots |
| Repeat the failure tests after every big change | `scripts/verify.sh` after deploys (seven saved runs; the demo guide requires 81 PASS); after D-10, D-12, D-20 and D-22 I repeated a full onboarding (employee 26). T-LC-04 and T-LC-06 still need a run on the 2 December desktops ws-1 to ws-4 | In progress |

# 4. Personal leadership

| What I did | Evidence | Why it shows leadership |
|---|---|---|
| Set the scope myself: no flavor, k3s on EC2 after the EKS denial, and the CS2 office reused | Design spec §2 (D1, D4, D12); probe output | I fit the scope to two weeks of solo work and the sandbox, with a written fallback |
| Kept cost under control: the session model, the CS2 stack destroyed, the database stopped between sessions | Cost report §1 and §2: CS3 cost 2.57 USD from 19 to 29 November | I set the cost rules before the build and checked them in Cost Explorer |
| Kept the platform up for the demo from 30 November, and wrote it down as a decision | Session brief §1; demo guide | I gave up the session model for the last days to have a live demo; the cost report §3 gives the hourly cost of the session resources |
| Took the security decisions myself: IT admins reach only their own desktop, no local screen lock, two risks fixed | Architecture Design §5.4; D-23; Security Implementation Report §8 | I made the trade-offs and wrote down the risks I accepted |
| Asked for the Windows desktops for the office roles on the delivery day <!--VERIFY--> | Screenshots `img/desktop-hr-windows.png`, `img/desktop-finance-windows.png` <!--VERIFY--> | I asked for a late change myself, and it needs the desktop tests again before the demo |
| Used AI openly and kept the decisions | AI usage log; LO5 | Every row records what I asked and what came back; the decisions marked "decided" in the design spec are mine |

![vSphere folder I544337 with the subfolders Network and Workstations](img/vsphere-folders.png)

# 5. My next steps

1. Book every teacher meeting at the start of the case, with a date in the plan, and log it in FeedPulse the same day.
2. Fill in my own column of the AI usage log at the end of each session. Several rows still say "to fill in".
3. Move `terraform apply` into the pipeline, so the infrastructure follows the same rule as the portal image.
