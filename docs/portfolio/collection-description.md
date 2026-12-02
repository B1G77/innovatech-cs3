# Introduction

This collection holds my individual project for Case Study 3. Innovatech wants automated, auditable onboarding and offboarding, with an HR self-service portal and a workstation per employee with the apps of their role. I built a hybrid platform: k3s, RDS, Step Functions and Keycloak on AWS, joined by a VPN to the office on Fontys vSphere, where each employee gets a desktop. I tested the result with 50 test cases, 48 on the live platform and 2 in CI: 47 pass and 3 pass in part.

# Project progress

## Phase 1: Analysis and probe (weeks 10-11)

I probed the AWS sandbox on 11 and 16 November and changed my first design with the results. The probe showed that EKS and RDS gp3 are denied, so I chose k3s on EC2 and RDS on gp2. I also found that the CS2 office VMs had lost their Systems Manager link, so CS3 had to register them again. See CS3 - LO1 Interoperability.pdf and CS3 - LO5 Professional Standard.pdf.

## Phase 2: Design and foundation (weeks 11-12)

On 18 November I wrote the Analysis & Requirements Document and the Architecture Design, and built the network, the database and the cluster in Terraform. 11 of 11 checks passed, and a test row survived a destroy and a redeploy. In the design meeting of 23 November Toon asked for the privileges and reachability of each account type, and I added a matrix for each to the design. See CS3 - LO1 Interoperability.pdf and CS3 - LO6 Personal Leadership.pdf.

## Phase 3: Build (week 12)

On 28 and 29 November I built the rest as code: the VPN and office firewall, the workstation builder on mgmt01, the HR portal, Keycloak with MFA, the onboarding and offboarding workflows, logging and monitoring. An audit against the requirements found defects, which I fixed before the first full deploy. See CS3 - LO3 Automation.pdf and CS3 - LO2 Securing.pdf.

## Phase 4: Tests and fixes (weeks 12-13)

I ran the test plan on the live platform and broke parts of it on purpose. I found 26 defects and fixed all of them. Onboarding took 7 min 32 s from request to an active account, and offboarding removed the last access after 80 s. See CS3 - LO2 Securing.pdf and CS3 - LO4 Manage and Control.pdf.

## Phase 5: Demo readiness and delivery (week 13)

I added status counters and a confirmation page to the HR portal, and offboarding now keeps the employee's work files in an encrypted archive on srv01 for 90 days. For the demo I kept four employees, one per role: HR and Finance work on Windows 10 desktops, and Developer and IT Admin on Ubuntu desktops. I recorded the feedback I received and my next steps. See CS3 - LO6 Personal Leadership.pdf and CS3 - LO5 Professional Standard.pdf.

## Phase 6: Design review and revision (2 and 3 December)

In the review of 2 December Toon found a missing central identity component: the workstations only had local accounts. Keycloak already held every employee, but nothing connected it to the desktops. I revised the design: Keycloak writes each employee to a central directory dc01 (Samba AD) on the office server network, and mgmt01 joins every new workstation to that domain, so the employee signs in on the desktop with the same account. The revision is in the Architecture Design §5.5 and the architecture diagram, with a build order; I have not built it yet. On the same day I fixed the Keycloak admin console, which the edge blocked with a 403. See CS3 - LO1 Interoperability.pdf and CS3 - LO6 Personal Leadership.pdf.
