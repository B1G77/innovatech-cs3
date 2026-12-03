# Introduction

This collection holds my individual project for Case Study 3. Innovatech wants onboarding and offboarding that run by themselves and leave an audit trail, with an HR self-service portal and a desktop for each employee with the applications of their role. I built a hybrid platform: k3s, RDS, Step Functions and Keycloak on AWS, joined by a VPN to the office on Fontys vSphere, where each employee gets a desktop. I tested the result with 50 test cases, 48 on the live platform and 2 in the pipeline: 47 passed and 3 passed in part.

# Project progress

## Phase 1: Analysis and the sandbox test

I tested the AWS sandbox before the design and changed my first plan with the results. Fontys blocks EKS and the gp3 disk type for the database, so I chose k3s on EC2 and a database on gp2. The office machines from Case Study 2 had lost their link with Systems Manager, so I registered them again. See CS3 - LO1 Interoperability.pdf and CS3 - LO5 Professional Standard.pdf.

## Phase 2: Design and foundation

I wrote the Analysis and Requirements Document and the Architecture Design, and built the network, the database and the cluster in Terraform. All 11 checks passed, and a test record survived a destroy and a rebuild. During the design I added a table of the rights and the reach of each account type. See CS3 - LO1 Interoperability.pdf and CS3 - LO6 Personal Leadership.pdf.

## Phase 3: Build

I built the rest as code: the VPN and the office firewall, the desktop builder on mgmt01, the HR portal, Keycloak with MFA, the onboarding and offboarding workflows, logging and monitoring. A review of the requirements against the code found problems, and I fixed them before the first full deploy. See CS3 - LO3 Automation.pdf and CS3 - LO2 Securing.pdf.

## Phase 4: Tests and fixes

I ran the test plan on the live platform and broke parts of it on purpose. I found 26 problems and fixed all of them. An onboarding took under eight minutes from the request to an active account, and an offboarding removed the last access in under two minutes. See CS3 - LO2 Securing.pdf and CS3 - LO4 Manage and Control.pdf.

## Phase 5: Demo readiness and delivery

I added status counters and a confirmation page to the HR portal, and an offboarding now keeps the employee's work files in an encrypted archive on srv01 for 90 days. For the demo I kept four employees, one for each role: HR and Finance work on Windows 10 desktops, and Developer and IT Admin on Ubuntu desktops. See CS3 - LO6 Personal Leadership.pdf and CS3 - LO5 Professional Standard.pdf.

## Phase 6: Design revision

A final review showed a missing central identity component: the desktops had only local accounts. Keycloak already held every employee, but nothing connected it to the desktops. I revised the design: Keycloak copies each employee to a central directory server, dc01, on the office server network, and mgmt01 joins every new desktop to it, so the employee signs in to the desktop with the same account as in the portal. Section 5.5 of the Architecture Design and the architecture diagram show the revision and the build order. I have not built it yet. In the last update before delivery I also fixed the Keycloak admin console, which the edge blocked. See CS3 - LO1 Interoperability.pdf and CS3 - LO6 Personal Leadership.pdf.
