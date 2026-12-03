---
title: LO1 Enhanced Interoperability: Evidence
subtitle: Innovatech Case Study 3 · one hybrid platform from AWS to the office on Fontys vSphere, with one login for every application
author: Gonçalo Barradas
org: Fontys ICT
date: 2 December 2026
footer: Gonçalo Barradas
code_font: Arial
text_color: black
---

# About this evidence

**Purpose.** This document shows how I researched, designed and built the Case Study 3 platform as one connected system. The services run in AWS: a small Kubernetes cluster, a database, the login service and the workflows that onboard and offboard employees. The employee desktops run in the office on Fontys vSphere. A VPN connects the two sites, and AWS Systems Manager lets the cloud manage the office machines. Employees sign in once with Keycloak and then reach the HR portal, their desktop and Grafana.

**Learning outcome.** *After conducting methodical research, you are able to analyze the requirements, provide advice, create a design, and implement the rollout for a sustainable infrastructure for a large SME organization based on the applicable standards, taking into account the various types of data, integrations, protocols, communication, and applications.*

**How it was produced.** I used the same approach as in Case Study 2. I researched the options, analysed the requirements, made a design, built it as code with Terraform, Ansible and Kubernetes, and tested it on the live system. Each part below shows what I did and what it proves.

| Part | What it shows | Result |
|---|---|---|
| 1.1 | Choosing a platform the sandbox allows | AWS blocks EKS in the sandbox, so I built my own Kubernetes cluster with k3s |
| 1.2 | Connecting the office to the cloud | Two VPN tunnels are up, and the cloud reaches the desktops through them |
| 1.3 | Managing the office machines from AWS | The workflow sends commands to the office without SSH |
| 1.4 | One onboarding across both sites | From the HR request to an active account in 7 min 32 s |
| 1.5 | One login for three applications | Each employee signs in once, with a password and a one-time code |
| 1.6 | Each employee reaches only their own desktop | Nobody opens another person's desktop, IT included |

# 1. Research and analysis

The case asks for automated onboarding and offboarding with an audit trail, an HR application in containers and a desktop for each employee. Today HR sends an e-mail to IT, and IT creates every account by hand. My solution has to connect a web application, a login service, a workflow engine, a database, the hypervisor and the desktops.

At the beginning of the development of Case Study 3, I tested what the AWS sandbox allows before I made the design. The test only read information and changed nothing. It showed that Fontys blocks Amazon EKS, the managed Kubernetes service, in every region I tried. The other services I needed were allowed: virtual machines, the database, the load balancer, the workflows and the hybrid registration for the office machines.

| Question | Options I compared | Choice | Why |
|---|---|---|---|
| Container platform | EKS, k3s on EC2, Kubernetes on vSphere, Google or Azure Kubernetes, Amazon ECS | k3s on three EC2 machines in two zones | EKS is blocked. k3s is a light, certified Kubernetes (K3s Project, n.d.). It runs in the same cloud as the other services and costs no extra fee. ECS is not Kubernetes |
| Where the desktops run | AWS, Fontys vSphere | Fontys vSphere, the office from Case Study 2 | I had already automated that office in Case Study 2, and the case allows a mix of cloud and on-premises |
| Link between office and cloud | Keep the Case Study 2 network hub, or connect the VPN to the new network | Connect the VPN to the new network | The old hub only served Case Study 2, so I removed it |
| Login service | Amazon Cognito, IAM Identity Center, Keycloak | Keycloak | Fontys controls Identity Center. Keycloak gives one login for the portal, the desktops and Grafana, and the workflow can create users through its API |
| Desktop access | A remote desktop password per employee, Apache Guacamole | Guacamole | The desktop opens in the browser after the Keycloak login. A separate desktop password would break the single login |
| Managing the office machines | SSH, Systems Manager | Systems Manager | The office machines open no ports, and the workflow and the security settings use the same channel |

# 2. Advice and design

![Logical architecture: services in AWS, workstations in the Fontys netlab](../diagrams/architecture.png)

All services run in AWS in Frankfurt. The office keeps its own two networks behind the firewall fw01: one for the desktops and one for the servers. The design allows only the connections in the table below and blocks everything else.

| Connection | How | What goes over it |
|---|---|---|
| Browser to the platform | HTTPS to CloudFront, which forwards to the load balancer and the cluster | The portal, the login page, the desktops and Grafana |
| Applications to Keycloak | OpenID Connect, the standard login protocol (Sakimura et al., 2014) | Login tokens with the user's role |
| Applications and workflows to the database | PostgreSQL over an encrypted connection | Employees, the audit log and the login data |
| Workflows to Keycloak and Guacamole | Their API, inside the AWS network | Create or disable users and desktop connections |
| Workflows to the office | Systems Manager commands; the office machines connect out, nothing connects in | Build a desktop, open or close its quarantine |
| mgmt01 to vCenter | The vSphere API over HTTPS | Clone, start and snapshot virtual machines |
| Guacamole to a desktop | Remote desktop on port 3389, through the VPN and fw01 | The desktop session |
| fw01 to AWS | Two encrypted IPsec tunnels, with BGP to share the routes | All traffic between the office and the cloud |

**Known gap.** The step from CloudFront to the load balancer is not encrypted, because the case has no domain name for a certificate. Only CloudFront can reach the load balancer, and every application still checks the Keycloak login.

**Last update before delivery.** I added Windows 10 desktops for the HR and Finance roles. Developer and IT Admin keep Ubuntu, because the developer needs Docker. The analysis had placed Windows desktops out of scope, so this changes the office design.

**Design revision: a central directory.** The desktops still had their own local accounts, so signing in to a desktop did not go through Keycloak. In the revised design, Keycloak copies every employee to a directory server in the office, dc01, which runs Samba Active Directory. mgmt01 adds each new desktop to that directory. The employee then signs in to the desktop with the same account as in the portal. The diagram shows dc01 in red because I have not built it yet. Section 5.5 of the Architecture Design describes it.

# 3. Realization and tests

## 1.1 A platform the sandbox allows, built from code

**What I did.** After the probe I chose k3s on EC2. Terraform builds the network, the database and the cluster, and one script starts a working session. The cluster has no public address. I manage it through a private Systems Manager tunnel.

**What it proves.** The platform choice rests on what the sandbox allows, not on assumptions. The Architecture Design lists what EKS would add and how my design covers each point. The automatic checks confirm three working nodes in two zones, none of them with a public address.

## 1.2 The VPN joins the two sites

**What I did.** Terraform creates an AWS Site-to-Site VPN (Amazon Web Services, n.d.-b): two encrypted tunnels between AWS and the Fontys network. fw01 holds the office end of both tunnels. Terraform stores the tunnel settings in AWS, and the fw01 setup reads them from there, so no key ends up in Git. BGP tells each side which networks sit behind the tunnels. Only the application subnets learn the office route, and the database subnets stay out of it.

![The VPN in the AWS console: both tunnels up, each with one BGP route](img/lo1-vpn-tunnels.png)

**What it proves.** Both tunnels have stayed up since the build, and each one shares its routes through BGP. The cluster reaches the desktops through them. If one tunnel goes down, the traffic moves to the other without any manual change.

## 1.3 The office machines are part of the cloud fleet

**What I did.** A script registers the office servers fw01, mgmt01 and srv01 in Systems Manager as hybrid nodes. Each registration code works for one machine and for one day (Amazon Web Services, n.d.-a). For each new desktop, mgmt01 creates a new code, registers the desktop and deletes the code again. A role tag on each desktop decides which security settings and applications Systems Manager installs.

![Fleet Manager: the three cluster nodes in AWS and the office machines, all online](img/lo1-fleet-manager.png)

**What it proves.** The workflow in AWS controls the office without SSH and without open ports. The Windows and Ubuntu desktops appear in the same list as the cloud servers. CloudTrail logs every command the workflow sends to mgmt01 and fw01.

## 1.4 One onboarding crosses both sites

**What I did.** HR fills in a form in the portal. A small Lambda function picks up the request and starts the onboarding workflow in Step Functions. The workflow creates the Keycloak account and asks mgmt01 to clone a desktop. It waits until the security settings are in place, asks fw01 to lift the quarantine and creates the desktop connection in Guacamole.

![One onboarding run of the final setup: every step on the success path finished](img/lo1-onboarding-run.png)

**What it proves.** One HR request drives every part, in the cloud and in the office, in the right order. In the test phase, four test employees each got an account, their own desktop with its own address and a working desktop connection. I sent those requests through the API, so I have not yet tested how easy the HR form is to use. For an Ubuntu desktop, the account was active after 7 min 32 s and the desktop opened after 9 min 11 s. The run in the picture built the Windows desktop of Finance and took 18 min 20 s.

## 1.5 One login for three applications

**What I did.** Keycloak has one entry for each application: the HR portal, Grafana and Guacamole. A fourth entry lets the workflow manage users. Guacamole uses its OpenID extension for the Keycloak login (Apache Software Foundation, n.d.). Every account needs a password and a one-time code from an authenticator app.

![The realm innovatech in Keycloak: one entry per application](img/lo1-keycloak-clients.png)

**What it proves.** All four role accounts sign in to the portal with a password and a code. Only IT opens Grafana, as administrator, and Developer and Finance get an access error on the HR pages. After one sign-in, the desktop opens without a second login. All three applications share one web address, and the Keycloak admin pages are blocked from the internet. The automatic test script passed all 81 checks.

## 1.6 Each employee reaches only their own desktop

**What I did.** Guacamole connects to the desktop over remote desktop on port 3389. Three layers limit that connection. In the cluster, a network rule lets Guacamole reach only the desktop network. On each desktop, the firewall accepts remote desktop only from the cluster. fw01 opens the connection only after the desktop's security settings have passed.

![HR's Windows 10 desktop ws-1 in the browser](img/lo1-desktop-hr.png)

**What it proves.** Each employee reaches only their own desktop, IT included. A direct link to another employee's desktop opens nothing, and another desktop or mgmt01 cannot connect to a desktop either. In the final setup, HR uses ws-1 and Finance ws-3 on Windows 10, and Developer uses ws-2 and IT Admin ws-4 on Ubuntu.

# 4. What I learned

Most of my problems appeared where two parts meet. Keycloak refused the requests of the workflow until I added a missing client scope. vCenter placed new desktops on a host my account could not see. The remote desktop service on Ubuntu could not read its own key. Each problem showed only when the whole chain ran, so my test plan follows one request from the HR form to the open desktop.

The sandbox probe taught me to check the limits before I design. I knew from the start that EKS was blocked, so I could compare the options and choose k3s on facts. Reusing the VPN and the Systems Manager setup from Case Study 2 saved time, because I had built and tested both before. The office stays a separate site with its own addresses, and the cloud reaches it only through the tunnels and Systems Manager.

# Sources

Amazon Web Services. (n.d.-a). *AWS Systems Manager hybrid activations*. AWS Systems Manager User Guide. https://docs.aws.amazon.com/systems-manager/latest/userguide/activations.html

Amazon Web Services. (n.d.-b). *What is AWS Site-to-Site VPN?* AWS Site-to-Site VPN User Guide. https://docs.aws.amazon.com/vpn/latest/s2svpn/VPC_VPN.html

Apache Software Foundation. (n.d.). *Using OpenID Connect for single sign-on*. Apache Guacamole Manual v1.6.0. https://guacamole.apache.org/doc/gug/openid-auth.html

K3s Project. (n.d.). *K3s documentation: Architecture and networking*. Retrieved 18 November 2026, from https://docs.k3s.io/

Sakimura, N., Bradley, J., Jones, M., de Medeiros, B., & Mortimore, C. (2014). *OpenID Connect Core 1.0*. OpenID Foundation. https://openid.net/specs/openid-connect-core-1_0.html
