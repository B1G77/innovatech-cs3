---
title: Innovatech Case Study 3: Analysis & Requirements
subtitle: Employee onboarding and offboarding: current process, requirements and traceability
author: Gonçalo Garcia Queiroz Barradas
date: 18 November 2026
---

Status: draft for Phase 1, 18 November 2026. Written with AI support (amber zone, logged in `docs/ai-usage-log.md`): Claude turned Gonçalo's design spec and the Canvas case text into this structure and the requirement tables. **Sections 2 and 3 are assumptions that Gonçalo confirms or changes**, because Canvas leaves the current process to the student ("assumed"). Items marked **[to confirm]** are open.

## 1. Context and problem

Innovatech Solutions has grown fast after Case Studies 1 and 2 (a hybrid office on Fontys vSphere, cloud services in AWS and a SOAR). The company now has more employees, devices and accounts to manage, and its process for people who join and leave has not kept up (Fontys ICT, 2026a).

The problem, in the words of the case:

- **Onboarding and offboarding are manual.** HR e-mails IT, IT creates accounts and prepares a machine by hand. The process is slow and causes "potential security oversights": accounts that stay active after someone leaves, and machines with different configurations.
- **HR has no self-service.** Every request goes through IT, which adds work for both departments.
- **New applications should run in containers**, starting with an HR application in which HR starts onboarding and offboarding itself.
- **GDPR** applies to all employee data, and **cost** must stay visible and under control.

In CS3 I answer this with an automated, auditable employee lifecycle, an HR portal on Kubernetes and a workstation per employee. The platform builds and hardens each workstation without manual steps and installs the applications of the employee's role. Zero Trust applies to all of it (Fontys ICT, 2026b).

## 2. Assumptions [to confirm by Gonçalo]

| # | Assumption | Why it matters |
|---|---|---|
| A1 | Innovatech has about **120 employees** and grows by about **5 new starters and 2 leavers per month** | Sizes the portal, the database and the cost estimate |
| A2 | **3 HR staff** start onboarding and offboarding; **2 IT admins** run the platform | Defines the roles in the identity provider |
| A3 | Four role profiles: **hr, developer, finance, it-admin**; each role has its own set of applications | Drives the role-based application policy (P3-03) |
| A4 | Every employee works on a **company-managed Linux desktop** in the office network (Fontys netlab vSphere), reached from a browser | Defines the "digital working environment" of the core assignment |
| A5 | Today HR keeps employee data in a **spreadsheet**, and IT creates accounts **by hand** in each system | The as-is process in section 3 |
| A6 | Working hours 08:00–18:00 CET; the portal must be available in those hours, the cluster may be stopped outside them in this project (cost) | Availability targets in section 6 |
| A7 | Only invented test persons are used (`Test Employee 1`, `test1@innovatech.example`) | GDPR and the Canvas AI policy: no real personal data |

## 3. Current process (as-is, assumed)

### 3.1 Onboarding today

| Step | Who | What happens | Typical time | Problem |
|---|---|---|---|---|
| 1 | Manager → HR | The manager e-mails HR: new person, start date, department | day 0 | Information arrives incomplete or late |
| 2 | HR | HR adds a row to the employee spreadsheet and e-mails IT | 1 day | Personal data in e-mail and in a shared spreadsheet (GDPR) |
| 3 | IT | IT creates the accounts one by one (mail, file share, apps) and picks groups from memory | 1–2 days | Wrong or too many rights; no record of who gave what |
| 4 | IT | IT prepares a desktop by hand from an old image and installs applications | 1–2 days | Every machine is a little different; patches missing |
| 5 | IT → employee | The password is handed over on paper or by e-mail | start day | Password shared in clear text |
| 6 | Employee | Logs in; things are missing, so they open tickets | first week | Lost working time, extra load on IT |

### 3.2 Offboarding today

| Step | Who | What happens | Problem |
|---|---|---|---|
| 1 | HR | HR updates the spreadsheet and tells IT if someone remembers | Often forgotten or late |
| 2 | IT | IT disables the accounts it knows about | Accounts in less-used systems stay active |
| 3 | IT | IT reuses the desktop without wiping it | Old data and rights remain on the machine |
| 4 | n/a | Nobody can show afterwards what IT removed and when | No audit trail; nobody enforces GDPR retention |

### 3.3 Pain points, summarised

| # | Pain point | Effect |
|---|---|---|
| PP1 | Manual, multi-hand-off process | Onboarding takes 3–5 working days; errors |
| PP2 | No single source of truth for employee data | Spreadsheet and e-mail copies of personal data |
| PP3 | Rights given by memory, not by role | Too many rights; lateral movement possible |
| PP4 | Desktops built by hand | Not compliant with a baseline; not reproducible |
| PP5 | Offboarding is forgotten or incomplete | Orphaned accounts: the main security risk of the case |
| PP6 | No audit trail | Cannot prove who did what (NIS2/GDPR accountability) |
| PP7 | HR depends on IT for everything | Workload on both departments |

## 4. Stakeholders

| Stakeholder | Interest | Uses |
|---|---|---|
| HR staff | Start onboarding and offboarding themselves, see status | HR portal |
| New employee | A working desktop with the right applications on day one, one login | Workstation through the browser |
| Leaving employee | Their data handled according to GDPR | n/a |
| IT / platform admins | Fewer manual tasks, a reproducible platform, clear access rights | Cloud console, Kubernetes, Git |
| Management | Security, compliance, predictable cost | Dashboards, cost report |
| Data Protection Officer | Lawful processing, minimisation, retention, audit | Audit log, GDPR section of the design |
| Fontys teachers (assessment) | Requirements met and explained | Demo, documents, evidence |

## 5. Functional requirements

Priority uses MoSCoW: **M** must, **S** should, **C** could.

| ID | Requirement | Priority | Case req. |
|---|---|---|---|
| FR-01 | HR starts an onboarding in the portal with name, e-mail, department and role | M | P3-01, P3-10 |
| FR-02 | Starting an onboarding creates the employee record (status `onboarding`) and starts an automated workflow | M | P3-01, P3-04 |
| FR-03 | The workflow creates the identity in the central identity provider and adds the user to the group of their role | M | P3-01, P3-10 |
| FR-04 | The workflow builds a workstation for the new employee from a template | M | P3-01, P3-02 |
| FR-05 | A new workstation is enrolled in device management and isolated (quarantine) until its security baseline has been applied and checked | M | P3-02 |
| FR-06 | The workstation receives exactly the applications of the employee's role; applications not allowed for that role are removed | M | P3-03 |
| FR-07 | After a successful baseline, the employee gets access to their own desktop through the browser, with single sign-on | M | P3-10 |
| FR-08 | HR is told by e-mail when an onboarding finished or failed, with the failed step | S | P3-01 |
| FR-09 | HR starts an offboarding in the portal; the identity is disabled and sessions are ended | M | P3-01 |
| FR-10 | Offboarding removes desktop access and destroys the workstation after a snapshot | M | P3-01, P3-02 |
| FR-11 | Every lifecycle action is recorded: who, what, which employee, when, result | M | P3-01 |
| FR-12 | HR sees a list of employees with their status | M | P3-04 |
| FR-13 | After the retention period, the platform anonymises offboarded records without manual action | S | GDPR |
| FR-14 | Users see only what their role allows (HR: all employees; employee: own record and own desktop; it-admin: everything + audit log) | M | P3-10 |
| FR-15 | The application is first deployed to an acceptance environment (`hr-test`), then to production (`hr-portal`) | S | DTAP |
| FR-16 | Platform admins get access to cloud resources and to the cluster through roles, not personal keys | M | P3-09 |
| FR-17 | Logs of the application, Kubernetes and the cloud end up in one central place, where admins can search them | M | P3-05 |
| FR-18 | Dashboards show the health and performance of the platform and the portal; the platform sends alerts on failure | M | P3-11 |
| FR-19 | Costs are reported per service and per environment, with budget alerts | M | P3-11, P3-12 |
| FR-20 | A licensing overview explains the licence and pay-per-use model of every component | M | P3-08 |

## 6. Non-functional requirements

| ID | Category | Requirement | Target / measure | Case req. |
|---|---|---|---|---|
| NFR-01 | Security | Zero Trust: every request is authenticated and authorised; no trust based on network location | Tokens on every API call; no implicit network trust | Core |
| NFR-02 | Security | Least privilege for people, workloads and network traffic | Default-deny network policies and firewall rules; roles per task | P3-06, P3-07, P3-09 |
| NFR-03 | Security | No public IP addresses on cluster nodes, database or workstations; no SSH from the internet | A script checks it | P3-07 |
| NFR-04 | Security | Multi-factor authentication for HR and admins | The identity provider enforces it | P3-10 |
| NFR-05 | Security | Git, logs and screenshots contain no secrets | Secrets manager; `git grep` check | Core |
| NFR-06 | Privacy | GDPR: only the six required employee fields; EU region only; encryption at rest and in transit; personal data masked in logs; retention period with anonymisation | Data model, region eu-central-1, TLS, log masking test | GDPR |
| NFR-07 | Availability | The portal survives the loss of one pod and of one worker node | ≥ 2 replicas over 2 zones; pod-kill and node-drain tests | Design for failure |
| NFR-08 | Availability | Employee data survives a redeploy of the cluster | Destroy and redeploy test: same rows, same IDs | Phase 1 |
| NFR-09 | Recoverability | An admin can restore the database | Daily backups, 7 days kept; failover test (Multi-AZ, test only) | P3-04 |
| NFR-10 | Performance | Portal pages load in < 1 s for 10 concurrent HR users (A2 with margin) | Measured in the test phase | P3-11 |
| NFR-11 | Performance | An onboarding (account + workstation + baseline) completes in < 30 minutes | Step Functions execution time | P3-01 |
| NFR-12 | Offboarding speed | Access is gone within 5 minutes of the offboarding request | Timed test | P3-01 |
| NFR-13 | Auditability | Every lifecycle run is traceable end to end | Workflow history + audit table + cloud audit log | P3-01 |
| NFR-14 | Maintainability | Everything is code in Git, and one script rebuilds it | Deploy from scratch | Core |
| NFR-15 | Cost | Monthly cost stays within the sandbox budget; I stop the cluster after every working session | Budget with alerts at 50/80/100 % | P3-12 |
| NFR-16 | Storage | Each kind of data uses the storage that fits it (relational, block, object) | Justified per data type | P3-13 |
| NFR-17 | Observability | Each log type has a defined retention period | Retention set per log group | P3-05 |
| NFR-18 | Usability | HR can onboard without IT help | Walk-through test with an HR persona | Business |

## 7. Traceability

Every case requirement and core item maps to at least one requirement above; the Architecture Design Document shows how the design meets each one.

| Case requirement | Requirements |
|---|---|
| REQ-NCA-P3-01 Automated, auditable provisioning | FR-01, FR-02, FR-03, FR-04, FR-08, FR-09, FR-10, FR-11, NFR-11, NFR-12, NFR-13 |
| REQ-NCA-P3-02 Devices enrolled and baselined before access | FR-04, FR-05, FR-10 |
| REQ-NCA-P3-03 Application deployment policies | FR-06 |
| REQ-NCA-P3-04 Database for new applications | FR-02, FR-12, NFR-08, NFR-09 |
| REQ-NCA-P3-05 Log parsing and management | FR-17, NFR-17 |
| REQ-NCA-P3-06 Micro-segmentation | NFR-02 |
| REQ-NCA-P3-07 Least-privilege firewall rules | NFR-02, NFR-03 |
| REQ-NCA-P3-08 Licensing and pay-per-use overview | FR-20 |
| REQ-NCA-P3-09 RBAC for cloud resources | FR-16, NFR-02 |
| REQ-NCA-P3-10 RBAC for the HR app and user environment, central IdP | FR-01, FR-03, FR-07, FR-14, NFR-04 |
| REQ-NCA-P3-11 Monitoring of health, performance, cost | FR-18, FR-19, NFR-10 |
| REQ-NCA-P3-12 Cost management and reporting | FR-19, NFR-15 |
| REQ-NCA-P3-13 Storage by performance, cost, data | NFR-16 |
| Core: Zero Trust | NFR-01, NFR-02, NFR-03, NFR-04, FR-05 |
| Core: GDPR | NFR-06, FR-13, FR-11 |
| Core: Design for failure | NFR-07, NFR-08, NFR-09 |
| Core: DTAP | FR-15 |

Pain points (section 3.3) to requirements: PP1 → FR-02..FR-08; PP2 → FR-02, FR-12, NFR-06; PP3 → FR-03, FR-14, NFR-02; PP4 → FR-04..FR-06; PP5 → FR-09, FR-10, NFR-12; PP6 → FR-11, NFR-13; PP7 → FR-01, FR-09, NFR-18.

## 8. Out of scope

- Real payroll, contracts or HR processes beyond onboarding and offboarding.
- Windows desktops, Microsoft Entra ID and Intune (paid licences; named as the commercial alternative in the licensing overview).
- Production-grade high availability for every component: I design and test availability where the case asks for it (portal, database).

## 9. References

European Parliament & Council of the European Union. (2016). *Regulation (EU) 2016/679 (General Data Protection Regulation)*. Official Journal of the European Union, L 119, 1–88. https://eur-lex.europa.eu/eli/reg/2016/679/oj

Fontys ICT. (2026a). *Case Study 3: Business context* [Canvas course page, course 15952]. Fontys University of Applied Sciences.

Fontys ICT. (2026b). *Case Study 3: Core assignments and requirements* [Canvas course pages, course 15952]. Fontys University of Applied Sciences.

Rose, S., Borchert, O., Mitchell, S., & Connelly, S. (2020). *Zero trust architecture* (NIST Special Publication 800-207). National Institute of Standards and Technology. https://doi.org/10.6028/NIST.SP.800-207
