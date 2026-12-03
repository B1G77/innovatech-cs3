---
title: LO6 Personal Leadership: Evidence
subtitle: Innovatech Case Study 3 · reflection, growth and next steps
author: Gonçalo Barradas
org: Fontys ICT
date: 2 December 2026
footer: Gonçalo Barradas
code_font: Arial
text_color: black
---

# About this evidence

**Purpose.** This document shows how I led my own work in Case Study 3: what I planned in each phase, what happened, what I decided and what I learned. It also shows what I did with my next steps from Case Study 2, how I worked as Security Officer in the group project ProfsTask, and which next steps I take. I kept the reflection system from Case Study 1 and 2.

**Learning outcome.** *You are aware of your own strengths and weaknesses, both in the field of ICT and in your personal development. You choose actions in line with your core values to promote your personal growth and develop your learning attitude.*

**How it was produced.** The facts come from my session brief, the design and its plan, the commit history, the test plan, the cost report and the AI usage log.

| Part | What it shows |
|---|---|
| 1 | Reflection per phase: plan, result, decision and lesson |
| 2 | Changes to my design during the case |
| 3 | What I did with my next steps from Case Study 2 |
| 4 | The decisions that show personal leadership |
| 5 | My role in the group project ProfsTask |
| 6 | My next steps |

# 1. Reflection per phase

## 1.1 Analysis and the sandbox test

- **Planned:** copy the assignment pages, test the sandbox before any design and plan regular feedback moments.
- **What happened:** the first test showed that Fontys blocks EKS in every region I tried, and the gp3 disk type for the database as well. A second test showed that the load balancer, the NAT gateway, Step Functions, hybrid registration and Secrets Manager were allowed. The office machines from Case Study 2 had lost their link with Systems Manager, so I had to register them again.
- **What I decided:** k3s on EC2 in place of EKS, and Case Study 3 takes over the running office of Case Study 2 on Fontys vSphere.
- **What I learned:** I kept my habit from Case Study 2 of testing first, so the platform choice rests on the test output from before the design.

## 1.2 Design and foundation

- **Planned:** the Analysis and Requirements Document, the Architecture Design and the first infrastructure code.
- **What happened:** my first commit held both documents, the diagrams and the Terraform code for the network, the database and the k3s cluster. All 11 checks passed, and a test record survived a destroy and a rebuild. One network test first reported that traffic was allowed when it should be blocked: a new pod has no network filter for about one second. A login session expired during a Terraform run and left a half-created database part, which I imported into Terraform.
- **What I decided:** I chose no extra flavor assignment, so all my time went to the core assignment, with one flavor written down as a fallback of about one and a half days. I removed the AWS stack of Case Study 2 and stopped the database between sessions to save cost.
- **What I learned:** the wrong test result pointed to a real gap. I recorded it, and the one-second gap is now an accepted risk in the Security Implementation Report, with a different network plugin as future work.

![The architecture design: the platform in AWS and the office on Fontys vSphere](../diagrams/architecture.png)

## 1.3 Build

- **Planned:** first the lifecycle automation and the access rights, then the portal, operations and testing, spread over about a week.
- **What happened:** the build ran later than planned, in one long session. I used Claude Code with three helper sessions to speed up the build. Every Terraform run, office change, commit and push needed my permission, and I reviewed each change. A review of the requirements against the code then found problems before the first full deploy.
- **What I decided:** fix the review findings before the first full deploy. I fixed eight, and the fixes were reviewed again.
- **What I learned:** the build started several days late, and a plan with dates made that delay visible early.

## 1.4 Test and fix

- **Planned:** run the test plan, then write the Security Implementation Report and the cost report.
- **What happened:** of 50 test cases, 47 passed and 3 passed in part, and none failed. I found 26 problems and fixed all of them; two are retested only in part. The first onboarding test ran without building a desktop, and it passed. The real onboarding of four employees on new desktops then found five problems in the desktop build. After the fixes, an onboarding took 7 min 32 s from the request to an active account and 9 min 11 s to the open desktop. An offboarding removed the last access after 80 seconds. A demo rehearsal showed that an idle desktop locked the employee out.
- **What I decided:** no lock screen on the desktops, because the Keycloak login with MFA and the Guacamole session protect them. From the remaining security risks I picked two to fix: no SSH from the desktops to the servers, and the Keycloak client of the automatic checks turned off outside the tests. I also decided to keep the platform running day and night until delivery.
- **What I learned:** a test that skips the office proves only half of the chain. Only the real run on Fontys vSphere showed the faults in the desktop build.

## 1.5 Demo readiness and delivery

- **Planned:** the presentation, the individual reflection and the upload of the portfolio.
- **What happened:** the HR portal got status counters, a status column in plain words and a confirmation page before an offboarding. An offboarding now keeps the employee's work files in an encrypted archive on srv01 for 90 days. I sorted the virtual machines in vSphere into two folders: Network for fw01, mgmt01 and srv01, and Workstations for the desktops. In the last update before delivery, HR and Finance moved to Windows 10 desktops. Developer and IT Admin kept Ubuntu, because the developer needs Docker.
- **What I decided:** four demo employees only, one for each role, with accounts named after the role.
- **What I learned:** a late change brings back my own next step from Case Study 2: repeat the tests after every big change. I onboarded the four role employees again on the new desktops, and the security settings passed on each. The tests of the role applications and of the own-desktop rule ran on the earlier Ubuntu desktops, and I have not repeated them on the Windows desktops.

# 2. Changes to my design during the case

| What I added | Why | Where it is |
|---|---|---|
| A table of rights for each account type: the portal, the desktop, the applications, admin rights on the desktop, MFA, Grafana, AWS, Kubernetes and vCenter | Each type of employee needs different rights, and MFA is now the same for every account | Section 5.4 of the Architecture Design |
| A table of where user information lives | Employee data sits centrally in Keycloak and in the HR database. Each desktop has one local account, which Guacamole uses for the session and mgmt01 uses to archive the work files | Section 5.4 of the Architecture Design |
| A table of what each account type can reach, port by port | IT admins reach only their own desktop. One test account for each type and one automatic check for each row prove it | Section 5.4 of the Architecture Design and the check script |
| A central directory for the desktops | The desktops still had only local accounts. In the revised design Keycloak copies every employee to a directory server, dc01, and mgmt01 joins each new desktop to it. The design and the build order are written down, but I have not built it yet | Section 5.5 of the Architecture Design and the architecture diagram |

# 3. What I carried over from Case Study 2

| Next step from Case Study 2 | What I did in Case Study 3 | Result |
|---|---|---|
| Ask for feedback during the case | I planned regular feedback moments in my way of working | Partly: I asked for feedback less often than I planned |
| Deploy only through the pipeline | GitHub Actions runs the tests and the Terraform checks on every push, and only the main branch may push the portal image | Partly: Terraform still runs from my laptop, through the deploy script and by hand for the parts that stay between sessions |
| Repeat the failure tests after every big change | I ran the check script after every deploy, saved seven runs, and the demo guide asks for all 81 checks to pass. After four larger fixes I repeated a full onboarding | Partly: the application tests still need a run on the final Windows desktops |

# 4. Personal leadership

| What I did | Why it shows leadership |
|---|---|
| I set the scope myself: no flavor, k3s on EC2 after the EKS block, and the office of Case Study 2 reused | I fit the scope to two weeks of solo work and to the sandbox, with a written fallback |
| I kept the cost under control: working sessions, the old AWS stack removed and the database stopped between sessions | I set the cost rules before the build and checked them in Cost Explorer. Case Study 3 alone cost 2.57 USD in its build weeks |
| I kept the platform running for the demo and wrote that down as a decision | I gave up the session model for the last days to have a live demo, and the cost report gives the price per hour |
| I took the security decisions myself: IT admins reach only their own desktop, no lock screen, and two extra risks fixed | I made the trade-offs and wrote down each risk I accepted |
| I moved HR and Finance to Windows desktops just before delivery | The change makes the office more realistic, and I know it needs the desktop tests again |
| I used AI to complement my work and reviewed all of its output myself | The AI usage log records each session, and every decision in the design is mine |

# 5. My role in the group project ProfsTask

Case Study 3 was individual work: I set the scope, the planning and every decision myself. In the group project ProfsTask I worked in Group 2 with Ibrahim, Mohammed, Keith and Konstantinos, coached by Raja, for the client Narrekappe B.V. There, Ibrahim leads the project and keeps the planning, and each member has one role. My role is Security Officer: I secure the credentials and access rights, harden the hypervisor, test the isolation between teams and write the security documentation for the client.

| What I did for the group | Why it matters for my development |
|---|---|
| I wrote the first version of the User Requirements Specification | The client approves it before the design starts, and the whole team builds on it. I gave security and isolation the most weight, because a lab full of vulnerable machines is only acceptable if nothing escapes it |
| I researched and wrote sub-question 4: how to keep the team networks apart | Network separation is my strongest field, after the Zero Trust work in Case Study 3. I advised an isolated network per team behind one firewall, with a second layer on each machine |
| I researched and wrote sub-question 5: how to import vulnerable machines | This was outside my own role. I compared four ways and advised a tested catalogue in Git, so a student request fits within 10 minutes |
| I took part in the meetings with the client and with our coach | I learned to present my part to people who decide on it, and to leave a decision to the client when it is theirs: the choice between a paid Tailscale plan and a self-hosted server |

**What I learned.** In a team my text is the starting point for other people's work, so I end each piece of advice with a clear choice and the open decisions. My strength in security fits the Security Officer role. Working inside someone else's planning is different from setting my own scope, and in the group I deliver my parts in the form and at the moment the team needs them.

# 6. My next steps

1. Plan the feedback moments at the start of the case, with a date in the plan, and record each one the same day.
2. Fill in my own column of the AI usage log at the end of each session.
3. Move the Terraform runs into the pipeline, so the infrastructure follows the same rule as the portal image.
