---
title: LO5 Professional Standard: Evidence
subtitle: Innovatech Case Study 3 · methodical research, professional products and a traceable way of working
author: Gonçalo Barradas
org: Fontys ICT
date: 2 December 2026
footer: Gonçalo Barradas
code_font: Arial
text_color: black
---

# About this evidence

**Purpose.** This document shows how I worked to a professional standard in Case Study 3. I researched before I designed, wrote one product for each deliverable, kept every change in Git with checks on every push, protected my own credentials, reported failures next to successes and used AI in the open. It also shows my work as Security Officer in the group project ProfsTask. The LO1 to LO4 documents hold the technical content; this one covers the way of working.

**Learning outcome.** *Both individually and in teams, you apply a relevant methodological approach used in the professional field to formulate project goals, involve stakeholders, conduct applied research, provide advice, make decisions, and deliver reports. In doing so, you keep in view the relevant ethical, intercultural, and sustainable aspects.*

| Part | What it shows | Result |
|---|---|---|
| 5.1 | Research before the design | A test of the sandbox showed that EKS is blocked, so I chose k3s before I designed the platform |
| 5.2 | Professional products | 15 deliverables in the order of the assignment, with a start page and a demo guide |
| 5.3 | Version control | 115 small commits, and every setting lives in Git |
| 5.4 | Quality checks on every push | 115 unit tests and a check of every Terraform part on each push |
| 5.5 | Security of my own work | No secret or long-lived AWS key in the repository or in the pipeline |
| 5.6 | Honest reporting | 47 of 50 test cases passed and 3 passed in part, and all 26 problems I found are fixed |
| 5.7 | Use of AI | AI complemented my work, I reviewed all of its output, and a log records each of the 15 sessions |
| 5.8 | Group project ProfsTask | As Security Officer in a team of five I wrote the first User Requirements Specification and two research sub-questions with advice for the client |

# 1. Research and analysis

## 5.1 Research before the design

I sorted my research by the strategies of the DOT framework (HBO-i, 2018).

| Strategy | What I did | What it gave me |
|---|---|---|
| Library | I saved a copy of the assignment pages at the beginning of the development of Case Study 3 and checked later that they had not changed. I read the official documentation of k3s, Kubernetes network rules, Amazon RDS and NIST SP 800-207. When an AI tool researched a question, I checked its key facts in the official documentation | k3s enforces Kubernetes network rules without extra software. The Guacamole login extension only signs a user in, so the desktop connections have to come from its database |
| Field | I tested the Fontys sandbox with a script. Each call only reads, is a dry run or points at something that does not exist, so it shows the permission and creates nothing. I also listed the virtual machines and templates in vSphere | Fontys blocks EKS in every region I tried and blocks the gp3 disk type for the database. The load balancer, the NAT gateway, IAM roles, hybrid registration, Secrets Manager and Step Functions are allowed |
| Workshop | I compared four platform options with their pros and cons: k3s on EC2, Kubernetes on Fontys vSphere, Google or Azure Kubernetes, and Amazon ECS | k3s on EC2, because the sandbox allows it, it keeps the cluster in the same cloud as the login service, the data, the logs and the costs, and it has no extra fee |
| Lab | I tested the requirements on the live platform and in the pipeline, including failures I caused on purpose, and wrote one script with 81 automatic checks | A test plan with 50 cases. One network test showed that a new pod has no network filter for about one second |

The sandbox also blocks the AWS pricing service. I took every price in the cost report and in the licensing overview from the public AWS price list (Amazon Web Services, 2026).

# 2. Professional products

## 5.2 One product for each deliverable

![The architecture diagram, drawn from code](../diagrams/architecture.png)

| Product | Phase | What it holds |
|---|---|---|
| 01 Analysis and Requirements | 1 | The current process, my assumptions, the requirements and how each one traces back to the case |
| 02 Architecture Design, with two diagrams | 1 | The platform choice, the network, access rights, Zero Trust, the GDPR and the known gaps |
| 03 to 09 | 2 to 4 | One document for each part I built: lifecycle automation, the login service, access rights, the edge and desktop access, the API, logging and monitoring |
| 10 Test Plan and Results | 4 | 50 test cases, the problem log and the evidence behind each result |
| 11 Security Implementation Report | 4 | Device security, network separation, the risks I accepted and a configuration guide |
| 12 Operational Documentation | 4 | Eleven runbooks, from a working session to restoring a leaver's work files |
| 13 Cost Management Report and 14 Licensing | 4 | The budget, the measured spend, the cost of one session and an estimate for production |
| 15 AI Usage Log | All | What I asked, what came back and what I did with it |

A build script creates the delivery folder from the repository: each deliverable as a PDF with a Word copy, the diagrams, the raw evidence and an export of the Git repository. A start page links each deliverable of the assignment to its file. I never edit the delivered copy. I change the repository and build again.

The demo guide lists the four demo employees, one for each role, the pages to open and where each requirement shows in the demo. It holds no passwords. A small script copies each password to the clipboard and shows the current one-time code.

![The employee list in the HR portal with the four demo employees](img/lo5-portal-hr.png)

# 3. Way of working

## 5.3 Version control

Each commit message says what changed and why, for example "no SSH on workstations, management through Systems Manager only". The repository is on GitHub. The security configuration guide states the rule I follow: every setting lives in Git, and I change it there and never on the machine itself, because Systems Manager and the deploy scripts overwrite local changes.

## 5.4 Quality checks on every push

The pipeline runs on every push and pull request. It runs the 66 unit tests of the portal and the 49 of the workflow functions, checks the format and the validity of every Terraform part, and builds the portal image. Only a push to the main branch sends the image to the registry, tagged with the commit ID, and every external action is pinned to a fixed version. On the live platform, one script runs 81 checks, and the last full run passed all of them.

## 5.5 Security of my own work

- No secret is stored in Git. The ignore file excludes the Terraform state and variable files, and the check script searches the code for passwords on every run.
- The passwords live in AWS Secrets Manager. The deploy scripts pass them to Kubernetes without writing them to disk.
- The pipeline has no stored AWS key. GitHub signs in to an AWS role that may only push the portal image.
- I manage AWS through single sign-on with MFA and one-hour sessions, without access keys. The vCenter login sits in a file outside the repository.
- I read every Terraform plan before I applied it, and the configuration guide asks the same. The test plan keeps passwords and one-time codes out of the evidence.
- One fix removed the last long-lived copy of the database master password from the cluster. A script now creates it for one task and deletes it afterwards.

**Ethics and cost.** Innovatech has no real employees, so I built and tested with invented people only, and no personal data went into AI prompts. A daily job anonymises the records of leavers after 30 days; I started it by hand in a test, and it changed only the old record. To limit cost, the cluster, the NAT gateway and the load balancer exist only during a working session, and the database stops after each one. For the final tests and the demo I decided to keep the platform running until delivery.

## 5.6 Honest reporting

I report failures next to successes. The test plan counts only the cases I ran: 47 passed and 3 passed in part, and each result says which part is open. The cost test stays partly passed, because Case Study 2 pushed the account spend over the budget. All 26 problems are fixed, and the test plan says that two of them are retested only in part, because their trigger depends on timing. The Security Implementation Report lists five risks I accepted, such as the unencrypted step between CloudFront and the load balancer, each with its future work.

A demo rehearsal in the browser found a problem that no automatic check saw: the desktop locked itself and asked for a password the employee never receives. I turned the lock screen off and retested it. When my own notes were wrong, I corrected them in the open. A first note said that the portal used the database master login. When I checked it in the cluster, the portal already used its own limited database account, and I corrected the problem log.

## 5.7 Use of AI

AI complemented my work, and I reviewed all of its output myself before it went into the platform or a document. I used Claude Code for research, code, text and test runs, and Codex for independent reviews. Every other deliverable opens with this statement, and the AI usage log has a row for each session with the date, the tool, what I asked, what came back and the zone of the Fontys AI policy.

- An AI review of my first infrastructure code found six problems. I checked each one and fixed all six.
- A second AI review compared every requirement with the code. I checked each finding in the code myself, fixed six problems and had the fixes reviewed again.
- AI helped me draft the test plan and the final texts. I checked every result in them against the live platform and the code.

I made the decisions: the hybrid platform on AWS and Fontys vSphere, k3s on EC2, taking over the office of Case Study 2, no domain name, management of the desktops through Systems Manager only, and no lock screen on the desktops.

# 4. Group project ProfsTask

## 5.8 Security Officer in a team of five

**The project.** In ProfsTask I worked in Group 2 with Ibrahim, Mohammed, Keith and Konstantinos, coached by Raja. Our client, Narrekappe B.V., wants a training environment where up to 30 security officers practise on deliberately vulnerable machines. One administrator manages the students, the machines and basic monitoring from one web portal. The teams must stay isolated from each other and from the management network, and at least five vulnerable machines must run at the same time on one older server.

**How the team worked.** The Project Plan sets one main research question and eight sub-questions, ranks the requirements with MoSCoW and splits the work into six sprints of two weeks, each with a result we can demonstrate. It also lists the risks with a mitigation for each one. Every team member has one role. Ibrahim leads the project and designs the environment with Mohammed, Keith and Konstantinos are DevOps engineers, and I am the Security Officer: I secure the credentials and access rights, harden the hypervisor, test the isolation between teams and write the security documentation for the client. I took part in the meetings with the client and with our coach.

| Product | What I did | What it gave the team |
|---|---|---|
| User Requirements Specification, first draft | I wrote the first version: the two actors, 26 functional requirements, each with a MoSCoW priority and an acceptance criterion, the non-functional requirements, the constraints and the out-of-scope list. Security and isolation carry the most weight, because a lab full of vulnerable machines is only acceptable if nothing escapes it | The baseline the client approves before the design starts. The team later extended it to a second version after a review |
| Research Document, sub-question 4: isolated team networks | I compared four ways to separate networks on one Proxmox server, two firewall options and remote access through Tailscale, and wrote the advice | One isolated virtual network per team, an OPNsense firewall as the only router, MAC and IP filtering on each student machine as a second layer, and one Tailscale subnet router per team. I left one decision open for the client: a paid Tailscale plan or a self-hosted Headscale server |
| Research Document, sub-question 5: importing vulnerable machines | I checked how VulnHub publishes its machines and compared manual import, Ansible, Packer and Ludus | A catalogue in Git with the download address, checksum and difficulty of each tested machine. Ansible imports and tests each machine once, and Terraform clones a template when a student asks for one, so a request fits within 10 minutes |

The research follows the DOT framework, like my individual work, and the advice in both sub-questions starts from the main risk: a student has root on a vulnerable machine and can change its address, so the hypervisor and the firewall must enforce the isolation.

# 5. What I learned

Research before design saved me a design the sandbox would have refused, because the first test already showed that EKS was blocked. An independent review adds a second view: the code review led to eight fixes, among them a firewall that accepted SSH from any address. A demo rehearsal finds problems the automatic checks miss, as the lock screen showed. Reporting partial results and correcting my own notes took more effort, and it made the test plan a document someone else can check. In the group project, other people build on what I write, so I end each piece of advice with a clear choice and name the decisions the client still has to make.

# Sources

Amazon Web Services. (2026). *AWS price list (eu-central-1), effective 1 November 2026* [Data set]. https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/index.json

Amazon Web Services. (n.d.). *What is AWS Secrets Manager?* AWS Secrets Manager User Guide. https://docs.aws.amazon.com/secretsmanager/latest/userguide/intro.html

GitHub. (n.d.). *Configuring OpenID Connect in Amazon Web Services*. GitHub Docs. https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws

HashiCorp. (n.d.). *terraform validate command reference*. Terraform documentation. https://developer.hashicorp.com/terraform/cli/commands/validate

HBO-i. (2018). *DOT framework: ICT research methods*. https://ictresearchmethods.nl
