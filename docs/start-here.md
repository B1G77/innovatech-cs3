---
title: "Innovatech Case Study 3: Start here"
subtitle: "What this folder holds and where each Canvas deliverable is"
author: Gonçalo Garcia Queiroz Barradas
date: 3 December 2026
---

I used AI to complement my work on this document, within the amber zone of the Fontys AI policy. I reviewed all of its output myself, and the AI usage log in docs/ai-usage-log.md records each session.

## 1. The solution in short

Innovatech has no real employees, so I built and tested the solution with four invented people, one per role: HR, developer, finance and IT. An HR employee starts onboarding in a self-service HR portal. AWS Step Functions then creates the Keycloak account, clones a desktop VM in the Fontys Netlab (Windows 10 for HR and Finance, Ubuntu 24.04 for Developer and IT Admin), gives the VM the baseline and the applications of the role through Systems Manager (Ansible on Ubuntu, a PowerShell baseline on Windows), and opens a Guacamole connection to it. Offboarding disables the account, cuts the desktop access, keeps the work files in an encrypted archive on srv01 for 90 days and archives the VM.

The portal runs on k3s on EC2 in eu-central-1 (one server and two agents in two zones), with PostgreSQL on Amazon RDS. CloudFront and an Application Load Balancer are the entry point. A site-to-site VPN joins AWS to the office firewall fw01. Fluent Bit ships the logs to CloudWatch; Prometheus and Grafana hold the metrics; AWS Budgets watches the spend.

The test plan has 50 cases: 47 pass, 3 pass in part, none fail. `scripts/verify.sh` runs 81 automatic checks against a deployed session.

After the review of 2 December I revised the design: Keycloak writes each employee to a central directory dc01 (Samba AD) in the office, and mgmt01 joins each workstation to that domain (02 Architecture Design, section 5.5). I have not built this revision yet.

## 2. What is in this folder

| Folder or file | What it holds |
|---|---|
| `0 Start here.pdf` | This page |
| `1 Code` | Everything that builds and runs the system: `terraform/` (eight roots), `k8s/` (orchestration files), `app/` (the HR portal), `lambdas/` (the lifecycle steps), `ansible/` (office firewall, servers and workstations), `db/` (schema), `scripts/` (deploy, verify, destroy and helpers), `.github/` (CI) |
| `2 Documents` | The deliverables as PDF, numbered in the order below. `Word/` has an editable copy of each; `Diagrams/` has the architecture and network diagrams (PNG and draw.io) |
| `3 Evidence` | The raw output of the test session of 29 and 30 November and of the sandbox probes of 11 and 16 November. The test plan names the file behind every result |
| `4 Git repository` | The exported Git repository with its full history. `git clone innovatech-cs3.bundle innovatech-cs3` restores it |
| `5 Portfolio` | The Portflow evidence per learning outcome and the collection description |

## 3. Where each Canvas deliverable is

| Phase | Deliverable | Where |
|---|---|---|
| 1 | Analysis & Requirements Document | 01 Analysis and Requirements |
| 1 | Architecture Design Document (Zero Trust, IAM) | 02 Architecture Design, with the diagrams in `Diagrams/` |
| 1 | Initial IaC scripts (containers, database) | `1 Code/terraform/network`, `platform`, `data`; `1 Code/db/schema.sql` |
| 2 | Onboarding and offboarding automation (functional prototype) | 03 Lifecycle Automation; `1 Code/lambdas`, `1 Code/terraform/lifecycle` |
| 2 | Configured identity provider | 04 Identity Provider Configuration; `1 Code/k8s/identity` |
| 2 | Device management configuration | 11 Security Implementation Report, section 3 (enrolment, baseline, application policy per role); runbook R6 in 12; `1 Code/ansible`, `1 Code/terraform/office` |
| 2 | IAM implementation report | 05 IAM Implementation Report |
| 2 | Reflection on planning and progress | 16 Individual Reflection, section 2 |
| 3 | Self-service portal (MVP) on a container platform | `1 Code/app`, `1 Code/k8s/portal`; shown live in the demo |
| 3 | Orchestration files | `1 Code/k8s` |
| 3 | API documentation | 07 API Documentation |
| 3 | Log management configuration | 08 Log Management Configuration |
| 4 | Test plan and results | 10 Test Plan and Results; raw output in `3 Evidence` |
| 4 | Security implementation report (endpoint, micro-segmentation) | 11 Security Implementation Report; 06 Edge and Desktop Access covers the entry point and the desktop gateway |
| 4 | Monitoring dashboard configuration | 09 Monitoring Dashboard Configuration |
| 4 | Final operational documentation | 12 Operational Documentation and Runbooks (runbooks R1 to R11); the architecture overview is 02, the security configuration guide is section 9 of 11, the cost report is 13 |
| 4 | Final cost management report | 13 Cost Management Report, with the price list in 14 Licensing and Pay-per-use |
| 2 to 4 | Updated and exported Git repository | `4 Git repository` |
| 4 | Individual reflection | 16 Individual Reflection |
| 4 | Final presentation | Given live in the final session |
| All | Traceable AI use | 15 AI Usage Log |

## 4. Where to start reading

For the design, read 01 and 02. For the proof that it works, read the summary in section 4 of 10 and open the matching file in `3 Evidence`. Document 11 explains the security controls and the risks I accepted, and 13 shows what the platform costs.

During the build the platform existed only in working sessions; for the demo it stays up from 30 November until the delivery. `scripts/deploy.sh` builds it, `scripts/verify.sh` checks it and `scripts/destroy.sh` removes the expensive parts again; runbook R1 in document 12 describes the steps.
