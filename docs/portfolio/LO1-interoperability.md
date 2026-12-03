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

**Purpose.** This document shows how I researched, designed and built the platform of Case Study 3 as one system. AWS runs the services: a k3s cluster on EC2, an RDS database, CloudFront with a load balancer, and Lambda with Step Functions. The office on Fontys vSphere runs the employee workstations. A site-to-site VPN with BGP joins the two sites. Systems Manager manages the office VMs, and Keycloak gives one login to the HR portal, the desktops and Grafana.

**Learning outcome.** *After conducting methodical research, you are able to analyze the requirements, provide advice, create a design, and implement the rollout for a sustainable infrastructure for a large SME organization based on the applicable standards, taking into account the various types of data, integrations, protocols, communication, and applications.*

**How it was produced.** I followed the same steps as in Case Study 2: research, a requirements analysis, a design, the build in Terraform, Ansible and Kubernetes, and tests on the live system. Each part below shows what I did and what it proves.

| Part | What it shows | Result |
|---|---|---|
| 1.1 | A platform choice based on a sandbox probe | The sandbox denies EKS, so Terraform builds k3s on EC2 |
| 1.2 | Office and cloud joined by IPsec with BGP | Two tunnels up, and the cluster reaches the workstations over them |
| 1.3 | Office VMs as Systems Manager hybrid nodes | The workflow sends commands to mgmt01 and fw01 without SSH |
| 1.4 | One onboarding crosses both sites | From the HR request to an active account in 7 min 32 s |
| 1.5 | One Keycloak login for the portal, the desktop and Grafana | Every account signs in once with password and TOTP |
| 1.6 | Remote desktop from the cluster to the own workstation only | No employee reaches another desktop, IT included |

# 1. Research and analysis

The case asks for automated and auditable onboarding and offboarding, an HR application in containers and a working environment per employee (Fontys ICT, 2026). Today HR e-mails IT, and IT creates the accounts in each system by hand. The solution must connect a web application, an identity provider, a workflow engine, a database, a hypervisor and the desktops.

At the beginning of the development of Case Study 3, I ran a read-only probe of the AWS sandbox and changed my first design with the results. A service control policy denies the EKS actions in every region I tried. EC2, RDS on gp2 storage, the load balancer, the NAT gateway, Systems Manager hybrid activations, Step Functions and CloudFront were allowed.

| Question | Options I compared | Choice | Why |
|---|---|---|---|
| Container platform | EKS, k3s on EC2, Kubernetes on vSphere, GKE or AKS, Amazon ECS | k3s on EC2: one server and two agents in two zones | The sandbox denies EKS. k3s is a certified Kubernetes distribution (K3s Project, n.d.). It keeps the cluster in the same cloud as identity, data, logs and cost, and has no control-plane fee. ECS is not Kubernetes |
| Where the desktops run | AWS sandbox, Fontys vSphere | vSphere, the office from Case Study 2 | Case Study 2 already automated that office with Systems Manager and Ansible, and the case allows hybrid setups |
| Link between office and cloud | The Case Study 2 VPN through its Transit Gateway, the same VPN on the new VPC | The VPN with BGP, now on a virtual private gateway of the new VPC | Case Study 3 takes over the office, so the old Transit Gateway is no longer needed |
| Identity | Amazon Cognito, IAM Identity Center, Keycloak | Keycloak with the realm innovatech | Fontys manages Identity Center. Keycloak is one identity provider for the portal, the desktops and Grafana, and it has the admin API the workflow needs |
| Desktop access | Plain remote desktop with a password per employee, Apache Guacamole | Guacamole | The desktop opens in the browser and the login goes through Keycloak. With a desktop password per employee, single sign-on and Zero Trust are only half met |
| Manage the office VMs | SSH, Systems Manager | Systems Manager hybrid nodes | No inbound ports, and the workflow and the baseline use the same channel |

# 2. Advice and design

![Logical architecture: services in AWS, workstations in the Fontys netlab](../diagrams/architecture.png)

AWS in eu-central-1 runs the container platform, identity, the workflows, the data and the monitoring. The office keeps its own networks behind the firewall fw01: workstations on 10.10.10.0/24 and servers on 10.10.20.0/24. The design allows only the flows below and denies the rest.

| Flow | Protocol and port | Data |
|---|---|---|
| Browser to CloudFront, the load balancer and Traefik | HTTPS 443 to CloudFront, then HTTP 80 with a secret origin header | The portal, the login, the desktops and Grafana |
| Portal, Grafana and Guacamole to Keycloak | OpenID Connect: authorisation code with PKCE for the portal and Grafana, implicit flow for Guacamole (Sakimura et al., 2014) | ID and access tokens with roles and groups |
| Portal, Lambdas, Keycloak and Guacamole to RDS | PostgreSQL 5432 with TLS | Employees, audit log, logins, connections |
| Lambdas to Keycloak and Guacamole | REST inside the VPC | Create and disable users and connections |
| The office Lambda to mgmt01 and fw01 | Systems Manager Run Command, with the agent connecting out over HTTPS | Build a workstation, open or close the quarantine |
| mgmt01 to vCenter | HTTPS, vSphere API | Clone, power, snapshot |
| Guacamole to a workstation | RDP 3389 over the VPN, through fw01 | The desktop session |
| fw01 to AWS | IKEv2 IPsec with two tunnels, BGP inside them | Routes for 10.10.0.0/16 and 10.50.0.0/16 |

**Known gap.** The hop from CloudFront to the load balancer is plain HTTP, because the case has no domain for a certificate. Only CloudFront reaches the load balancer, and every application still checks the Keycloak token.

**Last update before delivery.** I added Windows 10 desktops for the HR and Finance roles. Developer and IT Admin keep Ubuntu, the developer for Docker. The analysis had listed Windows desktops as out of scope, so this changes the design of the office.

**Design revision: a central directory.** The workstations had only local accounts, so the desktop sign-in did not use the central identity. In the revised design Keycloak writes each employee to a directory server dc01, a Samba Active Directory on 10.10.20.30, over LDAPS 636 through the VPN. mgmt01 joins each new workstation to that domain, and the desktop then accepts the same account as the portal. The diagram shows dc01 in red because I have not built it yet. Section 5.5 of the Architecture Design describes it.

# 3. Realization and tests

## 1.1 A platform the sandbox allows, built from code

**What I did.** After the probe I chose k3s on EC2. Terraform builds the network, the database and the cluster in separate parts, and one deploy script brings a working session up. The cluster API has no public endpoint; I reach it through a Session Manager tunnel.

**What it proves.** I based the platform on measured limits. The Architecture Design lists what EKS would add and how my design covers each point. The automatic checks confirm three Ready nodes in two zones and no public IP address on any node.

## 1.2 The VPN joins the two sites

**What I did.** Terraform defines an AWS Site-to-Site VPN (Amazon Web Services, n.d.-b). The customer gateway is the Fontys NAT address 145.220.75.5. Two tunnels run to a virtual private gateway with IKEv2, AES-256, SHA2-256 and Diffie-Hellman group 14. Terraform writes the tunnel settings to Parameter Store, and fw01 reads them with its Ansible role, so no key is in Git. Only the app subnets learn the office route over BGP; the data subnets do not.

![The VPN in the AWS console: both tunnels up, each with one BGP route](img/lo1-vpn-tunnels.png)

**What it proves.** Both tunnels have stayed up since the build, and each one carries a BGP route. The cluster in 10.50.10.0/23 reaches the workstations on RDP through them. When one tunnel fails, BGP moves the traffic to the other without a manual route change.

## 1.3 The office VMs are part of the cloud fleet

**What I did.** A registration script makes the office servers fw01, mgmt01 and srv01 hybrid managed nodes, with one activation per VM that is valid for one registration and one day (Amazon Web Services, n.d.-a). For each new workstation, mgmt01 creates an activation, registers the VM through VMware Tools and deletes the activation again. Tags for the role choose the baseline and the applications that Systems Manager applies.

![Fleet Manager: the three cluster nodes in AWS and the office VMs as managed nodes, all online](img/lo1-fleet-manager.png)

**What it proves.** The workflow in AWS controls the office without SSH and without inbound ports. Windows and Ubuntu workstations sit in the same list as the cluster nodes. CloudTrail shows the office role of the workflow sending Run Command to mgmt01 and fw01.

## 1.4 One onboarding crosses both sites

**What I did.** HR submits a form in the portal. A poller Lambda starts the onboarding workflow in Step Functions. The workflow creates the Keycloak user, lets mgmt01 clone the workstation, waits for the baseline, lets fw01 release the VM from quarantine and creates the Guacamole connection.

![One onboarding run of the final setup: every step on the success path finished](img/lo1-onboarding-run.png)

**What it proves.** One HR request drives AWS, Keycloak, vCenter, fw01 and Guacamole in the right order. In the test phase, four test employees each got one Keycloak user, one VM with its own address, one managed node and one desktop connection. I sent those requests through the API, so the usability of the HR form is still open. For an Ubuntu desktop, the request took 7 min 32 s to an active account and 9 min 11 s to the open desktop. The run in the picture built the Windows desktop of Finance and took 18 min 20 s.

## 1.5 One login for three applications

**What I did.** Keycloak 26.8.2 holds one client for each application: the HR portal, Grafana and Guacamole. A fourth client is the service account of the workflow. CloudFront passes the browser's host name, so each application builds its redirect addresses on the public address. Guacamole uses its OpenID extension (Apache Software Foundation, n.d.). Every account uses a TOTP code as a second factor.

![The realm innovatech in Keycloak: one client per application](img/lo1-keycloak-clients.png)

**What it proves.** All four role accounts sign in to the portal with password and TOTP. Only IT enters Grafana, as Admin, and Developer and Finance get 403 on the HR pages. After one sign-in, Guacamole opens without a new login. All three applications sit behind one CloudFront address. The load balancer is unreachable without CloudFront, and it blocks the Keycloak admin paths. The automatic check script ended with 81 of 81 checks passed.

## 1.6 Remote desktop from the cluster to the own desktop only

**What I did.** Guacamole speaks RDP to the workstation. Its network policy allows only the workstation network on port 3389. Each workstation accepts RDP only from the cluster's app subnets, and fw01 lets RDP in only after the baseline has passed.

![HR's Windows 10 desktop ws-1 in the browser](img/lo1-desktop-hr.png)

**What it proves.** Each employee reaches their own workstation and nothing else, IT included. A direct link to another employee's connection opens no session. A peer workstation and mgmt01 get no connection to a workstation on port 22 or 3389. In the final state HR uses ws-1 and Finance ws-3 on Windows 10, and Developer uses ws-2 and IT Admin ws-4 on Ubuntu.

# 4. What I learned

Most of my defects sat at the connection points between the parts. Keycloak 26.8.2 refused the admin calls of the workflow until I added a client scope. vCenter placed clones on an ESXi host that my account could not read. The remote desktop service on Ubuntu could not read its own key. Each failure showed only when the full chain ran, so my test plan follows one request from the HR form to the open desktop.

The sandbox probe taught me to measure limits before I design. I knew from the beginning of the development that EKS was denied, so I could compare the options and choose k3s on facts. Reusing the VPN and the Systems Manager registration from Case Study 2 saved time, because I had built and tested both before. The office stays a separate site with its own address plan, and the cloud reaches it only through the tunnels and Systems Manager.

# Sources

Amazon Web Services. (n.d.-a). *AWS Systems Manager hybrid activations*. AWS Systems Manager User Guide. https://docs.aws.amazon.com/systems-manager/latest/userguide/activations.html

Amazon Web Services. (n.d.-b). *What is AWS Site-to-Site VPN?* AWS Site-to-Site VPN User Guide. https://docs.aws.amazon.com/vpn/latest/s2svpn/VPC_VPN.html

Apache Software Foundation. (n.d.). *Using OpenID Connect for single sign-on*. Apache Guacamole Manual v1.6.0. https://guacamole.apache.org/doc/gug/openid-auth.html

Fontys ICT. (2026). *Case Study 3: Core assignments, requirements and platform options* [Canvas course pages, course 15952]. Fontys University of Applied Sciences.

K3s Project. (n.d.). *K3s documentation: Architecture and networking*. Retrieved 18 November 2026, from https://docs.k3s.io/

Sakimura, N., Bradley, J., Jones, M., de Medeiros, B., & Mortimore, C. (2014). *OpenID Connect Core 1.0*. OpenID Foundation. https://openid.net/specs/openid-connect-core-1_0.html
