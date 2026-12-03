---
title: LO2 Enhanced Securing: Evidence
subtitle: Innovatech Case Study 3 · Zero Trust and least privilege for the employee lifecycle, with MFA, a device check, fast offboarding and GDPR, tested on the live platform
author: Gonçalo Barradas
org: Fontys ICT
date: 2 December 2026
footer: Gonçalo Barradas
code_font: Arial
text_color: black
---

# About this evidence

**Purpose.** This document shows how I secured the employee lifecycle at Innovatech. Every account signs in with a second factor, and every request is checked against the user's role. A new desktop stays in quarantine until its security settings are in place, and a leaver loses all access within minutes. The document also shows how I handle employee data under the GDPR. I tested each control on the live platform and fixed the problems the tests found.

**Learning outcome.** *After conducting methodical research, you are able to analyze the requirements, provide advice, create a design, and implement modern and traditional advanced security measures including measures to increase business continuity, across all infrastructure domains based on the analyzed requirements of a large SME.*

**How it was produced.** I took the security requirements from the case and applied the NIST Zero Trust principles to each layer of the platform. I built every control as code, in Terraform, Ansible, the Kubernetes files, the portal and the workflow functions, and tested each one on the live platform. The tests ran on the Ubuntu desktops of earlier test employees. The final setup has four employees, one per role: HR and Finance on Windows 10 desktops, Developer and IT Admin on Ubuntu desktops.

| Part | What it shows | Result |
|---|---|---|
| 3.1 | A second factor and role checks for every account | A password alone gives no access, and all 29 role checks give the expected answer |
| 3.2 | Rights in the portal and on the desktops | Pages outside the role are refused, forged forms are rejected, and nobody opens another person's desktop |
| 3.3 | No public addresses and deny by default | Every layer blocks what it does not need to allow |
| 3.4 | Quarantine until the security settings pass | A new desktop reaches nothing until its settings are in place |
| 3.5 | Offboarding closes every way in | The last access was gone after 80 seconds, against a target of 5 minutes |
| 3.6 | GDPR and the work-file archive | Old records are anonymised, e-mail addresses are masked in the logs, and work files stay encrypted for 90 days |
| 3.7 | Security problems found and fixed | Nine problems, all fixed and tested again |

# 1. Research and analysis

My analysis found three security problems in the old process. Rights depend on what someone remembers, not on a role. Offboarding is forgotten or incomplete, so accounts stay active after someone leaves, and that is the main security risk in the case. And nobody can see who changed what. The case asks for a solution built on Zero Trust, with hardened devices, separated network segments, strict firewall rules and role-based access. I used NIST SP 800-207 as the frame: the network location gives no trust, access is decided per session, and the decision looks at the user and at the state of the device (Rose et al., 2020).

| Question | Options I compared | Choice | Why |
|---|---|---|---|
| Central identity | Local accounts in each system, a directory server such as FreeIPA or Active Directory, Keycloak, Microsoft Entra ID | Keycloak | One login for the portal, the desktop and Grafana, and the workflow can manage users through its API. Local accounts are the problem the case describes, and Entra ID needs paid licences |
| Device state | Access as soon as the desktop is cloned, or quarantine on fw01 | Quarantine until every security check reports success | A new device reaches nothing of the company before it is hardened |
| Work files after offboarding | Live home folders on a shared NFS server, or an encrypted archive at offboarding | An encrypted archive on srv01, kept for 90 days | Snap applications on Ubuntu break on network home folders, NFS without Kerberos sends files unencrypted, and one file server would be a single point of failure |

# 2. Advice and design

![The network design: CloudFront is the only way in, the servers and the database have private addresses only, and a new desktop stays in quarantine behind fw01](../diagrams/network-aws.png)

| Layer | Control | Default |
|---|---|---|
| Edge and AWS network | CloudFront is the only way in. The load balancer accepts only CloudFront with a secret header, and the database subnets have no internet route | Block incoming traffic |
| Kubernetes | A deny-all network rule in every namespace, with exceptions only where a service needs one. The portal runs under the strictest pod security level | Block |
| Office | fw01 releases a desktop from quarantine only after its checks pass, and each desktop has its own firewall | Drop |
| Identity | Four groups: hr, developer, finance and it-admin. A one-time code for every account, and access tokens that expire after 5 minutes | No access |

**GDPR by design.** I applied three GDPR principles: collect only what is needed, keep it only as long as needed, and keep it in the EU (European Parliament & Council of the European Union, 2016). The employee table holds only the six fields the case asks for, plus two timestamps. The services and the database run in Frankfurt and the desktops in the Fontys netlab. CloudFront may also serve users from edge locations in North America. Before a log line leaves the cluster, Fluent Bit hides the part of each e-mail address before the @. A scheduled job anonymises the records of offboarded employees after 30 days.

# 3. Realization and tests

## 3.1 A second factor and role checks for every account

**What I did.** Keycloak asks every new user to set a new password and to register an authenticator app at the first sign-in. Passwords need at least 12 characters, and repeated failed attempts lock the account for a short time. I tried to sign in as the HR and IT test accounts with the password alone, with a wrong code and with the right code. An automatic script checks 29 access decisions for the four role accounts and an anonymous visitor on every run.

![After the right password, Keycloak still asks for the one-time code](img/lo2-mfa-code.png)

**What it proves.** A stolen password alone gives no access: only the password with the code worked. Two failed attempts within one second locked the account for 60 seconds. HR was refused the audit log and IT could read it, and all 29 decisions matched the design.

## 3.2 Rights in the portal and on the desktop

**What I did.** The portal stores the login tokens in one encrypted cookie. Scripts on the page cannot read it, and other websites cannot use it to submit forms. Every form carries an extra token against forged requests, and the pages load content from the portal only. The portal checks the role before it looks at the input, and it stops an administrator from offboarding their own account. I sent the onboarding form without that token and with a wrong one, and I opened another employee's desktop link from each role.

**What it proves.** Both forged forms were rejected and created nothing. Developer and Finance were refused the employee list and the onboarding form, and only IT could read the audit log. For another employee's desktop, Guacamole answered that the connection does not exist, also for IT.

## 3.3 No public addresses and deny by default

**What I did.** The automatic script checks the addresses, the firewall groups and a database test from two namespaces. I also tried SSH to fw01 from the lab VPN, the management network and a desktop. I tried remote desktop and SSH to a desktop from another desktop and from mgmt01, and I requested the internal pages through CloudFront.

![The three cluster servers in EC2: no public IPv4 address, no public DNS name and no Elastic IP](img/lo2-no-public-ip.png)

**What it proves.** The servers and the office machines have private addresses only, the database is not public, and no firewall group lets in the whole internet. The same database test works from the portal's namespace and gets no answer from the test namespace. fw01 accepted SSH from the lab VPN and the management network, and refused a desktop and a cluster node. Another desktop and mgmt01 could not connect to a desktop, and the admin and metrics pages returned 403 from the internet.

## 3.4 Quarantine until the security settings pass

**What I did.** During real onboardings I followed the security checks in Systems Manager and the quarantine list on fw01. Then I blocked a desktop that was already released, while a desktop session was open on it.

**What it proves.** The gate held. Two new desktops stayed in quarantine while their first security run failed, and fw01 released no desktop before its first successful run. My first block rule let an open session continue. After the fix, a block stops all traffic between the cluster and the desktop, and a reconnect fails. One part is still open: the open Guacamole page froze and did not show a disconnect message within 120 seconds.

## 3.5 Offboarding closes every way in

**What I did.** I kept the portal session, an API token and the desktop of a test employee open. Then I offboarded the employee as HR and checked every few seconds which access still worked. HR now confirms each offboarding on a separate page first.

![HR confirms the offboarding and sees what the workflow will do](img/lo2-offboard-confirm.png)

**What it proves.** The portal session and the old API token were refused at once. The open desktop disconnected after 34 seconds. Keycloak disabled the user after 29 seconds, and a fresh login failed after 80 seconds, well within the target of 5 minutes. The workflow removed the desktop connection, blocked the desktop on fw01, removed it from Systems Manager and archived the virtual machine with a snapshot.

## 3.6 GDPR and the work-file archive

**What I did.** I set the offboarding date of one record 31 days back and ran the anonymisation job by hand. A test pod wrote an invented e-mail address to its log. For the archive, I put a document with a known checksum on a desktop, offboarded the employee, restored the archive and tried to attack the archive store on srv01.

![Desktop sign-ins in CloudWatch: the part of the e-mail address before the @ is masked in every line](img/lo2-masked-email.png)

**What it proves.** Only the old record was anonymised, and its Keycloak user was deleted; the other records kept their values. CloudWatch shows the address as ***@innovatech.test, never in full. The archive is encrypted with age before it reaches the disk of mgmt01, and srv01 keeps it unchangeable for 90 days. Reading it back, opening a shell and deleting it with the upload key all failed. Even root got "Operation not permitted", and the restored document had the same checksum.

## 3.7 Security problems found and fixed

**What I did.** I reviewed the code and ran the tests, and together they found nine security problems. Before delivery I also closed SSH from the desktops to the servers on fw01, and I turned off the Keycloak client of the automatic checks outside test sessions.

**What it proves.** I fixed all nine and tested each one again. Two examples: the quarantine gate first released a desktop after any single successful check instead of all of them, and fw01 first accepted SSH from any address. The Security Implementation Report describes each fix and its retest.

# 4. What I learned

The tests found problems that reading the code did not. The clearest one: the block rule on fw01 looked right, but an open session survived it, because the firewall lets existing connections through first. Now I test each control against an open session as well as a new connection.

I also learned that least privilege includes removing paths nobody uses. The SSH server on the desktops served no real purpose, so I removed it. Each control I add needs a test that tries to break it, and each risk I keep needs a written decision in the security report.

# Sources

European Parliament & Council of the European Union. (2016). *Regulation (EU) 2016/679 (General Data Protection Regulation)*. Official Journal of the European Union, L 119, 1–88. https://eur-lex.europa.eu/eli/reg/2016/679/oj

Keycloak. (n.d.). *Server administration guide*. https://www.keycloak.org/docs/latest/server_admin/

Kubernetes Authors. (n.d.). *Network policies*. Kubernetes Documentation. https://kubernetes.io/docs/concepts/services-networking/network-policies/

Kubernetes Authors. (n.d.). *Pod Security Standards*. Kubernetes Documentation. https://kubernetes.io/docs/concepts/security/pod-security-standards/

Rose, S., Borchert, O., Mitchell, S., & Connelly, S. (2020). *Zero trust architecture* (NIST Special Publication 800-207). National Institute of Standards and Technology. https://doi.org/10.6028/NIST.SP.800-207
