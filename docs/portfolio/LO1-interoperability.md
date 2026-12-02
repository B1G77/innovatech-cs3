---
title: LO1 Enhanced Interoperability: Evidence
subtitle: Innovatech Case Study 3 · one hybrid platform from AWS to the office on Fontys vSphere, with one login for every application
author: Gonçalo Garcia Queiroz Barradas (SN 5299543)
date: 2 December 2026
footer: Gonçalo Barradas
code_font: Arial
---

# About this evidence

**Purpose.** This document shows how I researched, designed and built the platform of Case Study 3 as one system. AWS runs the services: a k3s cluster on EC2, RDS, CloudFront and a load balancer, Lambda and Step Functions. The office on Fontys vSphere runs the employee workstations. A site-to-site VPN with BGP joins the two sites, Systems Manager manages the office VMs, and Keycloak gives one login to the HR portal, the desktops and Grafana.

**Learning outcome.** *After conducting methodical research, you are able to analyze the requirements, provide advice, create a design, and implement the rollout for a sustainable infrastructure for a large SME organization based on the applicable standards, taking into account the various types of data, integrations, protocols, communication, and applications.*

**How it was produced.** I followed the same steps as in Case Study 2: research, a requirements analysis (`docs/analysis-requirements.md`), a design (`docs/architecture-design.md`), the build in Terraform, Ansible and Kubernetes manifests, and tests on the live system (`docs/test-plan.md`). Each part below shows what I did, the result and what it proves.

| ID | What it shows | Requirement | Result |
|---|---|---|---|
| 1.1 | Platform choice based on a sandbox probe | Core (container platform), NFR-14 | EKS denied by the sandbox; k3s on EC2 built from code (T-PLAT-01) |
| 1.2 | Office and cloud joined by IPsec with BGP | FR-04, FR-07, NFR-03 | The cluster opens RDP to the workstations over the tunnels (T-LC-06) |
| 1.3 | Office VMs as Systems Manager hybrid nodes | P3-01, P3-02, FR-04, FR-05 | Run Command reaches mgmt01 and fw01 (T-LC-14) |
| 1.4 | One onboarding crosses both sites | P3-01, FR-02 to FR-07, NFR-11 | Request to `active` in 7 min 32 s (T-LC-07) |
| 1.5 | One Keycloak login for portal, desktop and Grafana | P3-10, FR-07, FR-14, NFR-01, NFR-04 | T-PORT-01, T-PORT-02, T-LC-06, T-SEC-06 pass |
| 1.6 | RDP from the cluster to the own workstation only | P3-10, FR-07, NFR-02 | T-LC-06 and T-SEC-05 pass |

# 1. Research and analysis

The case asks for automated, auditable onboarding and offboarding, an HR application in containers and a working environment per employee (Fontys ICT, 2026). Today HR e-mails IT, and IT creates accounts in each system by hand (pain points PP1 to PP7 in the analysis). So the solution must connect many parts: a web application, an identity provider, a workflow engine, a database, a hypervisor and the desktops. I ran a read-only probe of the AWS sandbox on 11 and 16 November (`scripts/probe-sandbox.sh`, output in `docs/evidence/raw/`) and changed my first design with the results. It showed that a service control policy denies the EKS actions I tried, in every region I tried. RDS gp2, EC2, the ALB, the NAT gateway, SSM hybrid activations, Step Functions and CloudFront were allowed.

| Question | Options I compared | Choice | Why |
|---|---|---|---|
| Container platform | EKS, k3s on EC2, Kubernetes on vSphere, GKE or AKS, Amazon ECS | k3s on EC2: 1 server and 2 agents in two zones | EKS is denied. k3s is a fully compliant Kubernetes distribution (K3s Project, n.d.), keeps the cluster in the same cloud as identity, data, logs and cost, and has no control-plane fee. ECS is not Kubernetes |
| Where the desktops run | AWS sandbox, Fontys vSphere | vSphere, the office from CS2 (decision D2) | CS2 already automated that office (SSM enrolment, Ansible), and the Canvas platform page allows hybrid setups |
| Link office ↔ cloud | CS2 VPN through the CS2 Transit Gateway, CS2 VPN on the CS3 VPC | CS2 VPN with BGP, now on a virtual private gateway of the CS3 VPC | CS3 takes over the office, so CS2 and its Transit Gateway are no longer needed (decision D12) |
| Identity | Amazon Cognito, IAM Identity Center, Keycloak | Keycloak with realm `innovatech` | Fontys manages Identity Center; Keycloak is one identity provider for portal, desktops and Grafana, with the admin API the workflow needs |
| Desktop access | Plain remote desktop (xrdp) with a password per employee, Apache Guacamole | Guacamole | The desktop opens in the browser and the login goes through Keycloak; with xrdp passwords P3-10 and Zero Trust are only half met |
| Manage the office VMs | SSH, Systems Manager | Systems Manager hybrid nodes | No inbound ports; the workflow and State Manager use the same channel (D-20) |

# 2. Advice and design

![Logical architecture: services in AWS, workstations in the Fontys netlab](../diagrams/architecture.png)

AWS (eu-central-1) runs the container platform, identity, workflow, data and monitoring. The office keeps its own networks: workstations on 10.10.10.0/24 and servers on 10.10.20.0/24, behind fw01. The design allows only these flows and denies the rest.

| Flow | Protocol and port | Data |
|---|---|---|
| Browser → CloudFront → ALB → Traefik | HTTPS 443 to CloudFront; HTTP 80 with header `X-Origin-Verify` behind it | Portal, `/auth`, `/desktop`, `/grafana` |
| Portal, Grafana, Guacamole ↔ Keycloak | OIDC (Sakimura et al., 2014): authorisation code + PKCE (portal, Grafana), implicit flow (Guacamole) | ID and access tokens with roles and groups |
| Portal, Lambdas, Keycloak, Guacamole → RDS | PostgreSQL 5432 with TLS | Employees, audit log, logins, connections |
| Lambdas → Keycloak and Guacamole | REST over `http://10.50.10.10` inside the VPC | Create and disable users and connections |
| Lambda `office` → mgmt01 and fw01 | SSM Run Command; the agent connects out over HTTPS | `workstation.sh`, `quarantine.sh` |
| mgmt01 → vCenter | HTTPS, vSphere API (govc) | Clone, power, snapshot |
| guacd → workstation | RDP 3389 over the VPN, through fw01 | The desktop session |
| fw01 ↔ AWS | IKEv2 IPsec, two tunnels; BGP inside them (ASN 65010 and 64512) | Routes 10.10.0.0/16 and 10.50.0.0/16 |

**Known gap.** The hop from CloudFront to the ALB is plain HTTP, because the case has no domain for a certificate. Only CloudFront reaches the ALB, and every application still checks the Keycloak token.

**Change on 2 December.** I added Windows 10 desktops for the HR and Finance roles; the Developer and IT Admin keep Ubuntu, the developer for Docker. The analysis listed Windows desktops as out of scope (section 8), so this changes the design of the office.

**Revision after the review of 2 December.** The workstations had only local accounts, so the desktop sign-in did not use the central identity. In the revised design Keycloak writes each employee to a directory dc01 (Samba AD, 10.10.20.30) over LDAPS 636 through the VPN, and mgmt01 joins each new workstation to the domain. The desktop then accepts the same account as the portal. The diagram shows dc01 in red because I have not built it yet (Architecture Design §5.5).

# 3. Realization and tests

## 1.1 A platform the sandbox allows, built from code

**What I did.** After the probe I chose k3s on EC2 (decision of 18 November). Terraform builds the network, the database and the cluster in separate roots, and `scripts/deploy.sh` brings a working session up. The cluster API has no public endpoint; I reach it through a Session Manager tunnel.

**What it proves.** I based the platform on measured limits, and I listed what EKS would add and how my design covers each point (Architecture Design §2.2). The checks in `scripts/verify.sh` confirm three Ready nodes, two zones and no public IP on any node (T-PLAT-01).

## 1.2 The VPN joins the two sites

**What I did.** `terraform/network/vpn.tf` defines an AWS Site-to-Site VPN (Amazon Web Services, n.d.-b): the customer gateway (the Fontys NAT 145.220.75.5), the virtual private gateway and two tunnels with IKEv2, AES256, SHA2-256 and DH group 14. Terraform writes the tunnel settings to Parameter Store, and fw01 reads them with its Ansible role, so no key is in Git. Only the app subnets learn the office route over BGP; the data subnets do not.

**What it proves.** The T-SEC-03 record lists the two tunnels on fw01 as the interfaces `xfrm1` and `xfrm2`. The cluster in 10.50.10.0/23 reaches the workstations on RDP over these tunnels (T-LC-06). With BGP, a dead tunnel is routed around without a manual route change.

## 1.3 The office VMs are part of the cloud fleet

**What I did.** `scripts/office/register.sh` registers the office servers, such as fw01 and mgmt01, as hybrid managed nodes (`mi-...`) with one activation per VM, valid for one registration and one day (Amazon Web Services, n.d.-a). For each new workstation, mgmt01 creates its own activation, registers the VM through VMware Tools and deletes the activation. Tags (`Role`, `AppRole`) choose the State Manager association with the baseline and the role's applications.

**What it proves.** The workflow in AWS controls the office without SSH and without inbound ports. CloudTrail shows the role `innovatech-cs3-lifecycle-office` sending Run Command to mgmt01 (`mi-06af485e88617cc9d`) and fw01 (`mi-0f7bd27919a553d1f`) (T-LC-14).

## 1.4 One onboarding crosses both sites

**What I did.** HR submits a form in the portal. The poller Lambda starts `innovatech-cs3-onboard`. The workflow creates the Keycloak user, has mgmt01 clone `ws-<id>`, waits for the baseline, lets fw01 release the VM from quarantine and creates the Guacamole connection.

![Step Functions: the onboarding run, step by step](img/stepfunctions-onboard.png)

**What it proves.** One HR request drives AWS, Keycloak, vCenter, fw01 and Guacamole in the right order. On 30 November four employees (15 to 18) each got one Keycloak user, one VM on its own address (10.10.10.115 to .118), one managed node and one desktop connection (T-LC-02, partly pass: I sent the requests through the API, so the HR usability part stays open). Employee 26 went from request to `active` in 7 min 32 s and to the own desktop in 9 min 11 s (T-LC-07).

## 1.5 One login for three applications

**What I did.** Keycloak 26.8.2 holds the clients `hr-portal`, `grafana` and `guacamole`. CloudFront passes the browser's `Host` header, so each application builds its redirect URLs on the public address. Guacamole uses its OpenID extension (Apache Software Foundation, n.d.). Every account uses TOTP.

**What it proves.** All four accounts sign in to the portal with password and TOTP (T-PORT-01). Only IT enters Grafana, as Admin, and developer and finance get 403 on HR pages (T-PORT-02). After one sign-in, Guacamole opens without a new login (T-LC-06). All three sit behind one CloudFront address, and the ALB is unreachable without CloudFront and blocks the Keycloak admin paths (T-SEC-06). Verify run 7 ended with 81 PASS and exit 0. Today the four demo accounts are HR, Developer, Finance and IT Admin with ids 1 to 4.

## 1.6 RDP from the cluster to the own desktop only

**What I did.** guacd speaks RDP to the workstation. Its NetworkPolicy allows only 10.10.10.0/24 on port 3389. Each workstation accepts RDP only from 10.50.10.0/23, and fw01 lets RDP in only after the baseline.

![HR's Windows 10 desktop ws-1 in the browser](img/desktop-hr-windows.png) <!--VERIFY-->

![A direct link to another employee's connection opens no session](../evidence/2026-11-29-session/T-LC-06-other-link.png)

**What it proves.** Each employee reaches their own `ws-<id>` and nothing else, also IT (T-LC-06). A peer workstation and mgmt01 get no connection to a workstation on 22 or 3389 (T-SEC-05). In the final state HR uses ws-1 and Finance ws-3 on Windows 10, and Developer ws-2 and IT Admin ws-4 on Ubuntu.

# 4. What I learned

Most of my defects sat at the connection points between the parts. Keycloak 26.8.2 refused the workflow's Admin API calls until I added a client scope (D-08). vCenter placed clones on an ESXi host my account could not read (D-16). xrdp could not read its own key (D-18). Each failure showed only when the full chain ran. For that reason my test plan follows one request from the HR form to the open desktop.

The sandbox probe taught me to measure limits before I design. EKS was denied, and because I knew it on 11 November, I could compare the options and choose k3s on facts. Reusing the CS2 VPN and the SSM registration saved time, because I had built and tested them before. The office stays a separate site with its own address plan, and the cloud reaches it only through the tunnels and Systems Manager.

# Sources

Amazon Web Services. (n.d.-a). *AWS Systems Manager hybrid activations*. AWS Systems Manager User Guide. https://docs.aws.amazon.com/systems-manager/latest/userguide/activations.html

Amazon Web Services. (n.d.-b). *What is AWS Site-to-Site VPN?* AWS Site-to-Site VPN User Guide. https://docs.aws.amazon.com/vpn/latest/s2svpn/VPC_VPN.html

Apache Software Foundation. (n.d.). *Using OpenID Connect for single sign-on*. Apache Guacamole Manual v1.6.0. https://guacamole.apache.org/doc/gug/openid-auth.html

Fontys ICT. (2026). *Case Study 3: Core assignments, requirements and platform options* [Canvas course pages, course 15952]. Fontys University of Applied Sciences.

K3s Project. (n.d.). *K3s documentation: Architecture and networking*. Retrieved 18 November 2026, from https://docs.k3s.io/

Sakimura, N., Bradley, J., Jones, M., de Medeiros, B., & Mortimore, C. (2014). *OpenID Connect Core 1.0*. OpenID Foundation. https://openid.net/specs/openid-connect-core-1_0.html
