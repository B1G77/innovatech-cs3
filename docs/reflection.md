---
title: "Innovatech Case Study 3: Individual reflection"
author: Gonçalo Garcia Queiroz Barradas
date: 2 December 2026
---
## 1. My learning

Kubernetes was a new experience for me, and k3s in particular. Fontys blocks EKS in the sandbox, so I ran k3s, a lightweight Kubernetes distribution, on three EC2 servers. I had to set up and understand parts that EKS would have managed for me, and I now know how a small cluster runs the portal, Keycloak and Guacamole side by side.

The problems with Guacamole surprised me the most. Guacamole signs in to the remote desktop for the employee, so the employee never knows the local password. That one design choice caused several faults I did not expect: no RDP login worked until xrdp could read its TLS key, an idle desktop locked the employee out, the first-login wizard of Ubuntu caught the first clicks, and VS Code asked for a keyring password. I only found these when I onboarded real employees on the office desktops, and each fix went into the desktop build.

The hardest part of this semester was not technical. Getting feedback was the most difficult thing for me, and it is the skill I most want to improve.

## 2. The project process

I planned regular feedback moments, but I asked for feedback less often than I planned. Next time I would ask for more feedback, and much sooner, so it can still change the design. The feedback I did get was useful. Toon's feedback about Keycloak found a problem in my design, and I changed the design because of it.

## 3. Teamwork

Case Study 3 was individual work, so my teamwork this semester was the group project ProfsTask. I worked in Group 2 with Ibrahim, Mohammed, Keith and Konstantinos, coached by Raja. I was the Scrum master and the Security Officer.

Communication went well. When Raja asked about it, we could say that we had no problems working together. Each of us had a clear role, and we shared our meeting reports in FeedPulse. The client asked for a team actor and a use case diagram in the requirements, and Raja asked for a table that links each research sub-question to a DOT method.

The difficult part was the dependence on things outside our control. In our status meeting we still had no access to the server environment and EduCloud, and the choice of backend and domain was open. Raja then asked to see progress on the implementation from the next week.

As Scrum master I saw that a team needs short, regular check-ins. The same lesson applies to my own work: I should ask for feedback early.

## 4. HBO-i competencies and learning outcomes

### LO1 Enhanced Interoperability

I connected a platform in AWS with an office on Fontys vSphere through a site-to-site VPN. The hard part of a hybrid design is the link between the two sides: routes, names and firewall rules must match on both ends. A test must cover the whole chain, from the HR portal to the desktop in the office.

### LO2 Enhanced Securing

I applied Zero Trust. Every employee signs in through Keycloak with MFA, a desktop joins only after its baseline check, and an IT admin reaches only their own desktop. An offboarding removed the last access in under two minutes. The hardest trade-off was the lock screen. I turned it off, because the Keycloak login with MFA and the Guacamole session already protect the desktop.

### LO3 Enhanced Automation

I automated the employee lifecycle with Step Functions, Lambda, Terraform and Ansible. An onboarding took about seven and a half minutes from the request to an active account, without manual steps. Automation also needs a way back: a failed step marks the employee as failed, and HR can start the workflow again.

### LO4 Manage & Control Enhanced

Monitoring is only finished when an alert reaches a person. My first e-mail test failed because I had not confirmed the subscription. I kept the cost low by running the cluster only during working sessions, and I tested recovery by breaking parts of the platform on purpose.

### LO5 and LO6 Personal development

My strengths are security and network design, and testing before I decide, as the sandbox test that showed the EKS block. My weakness is asking for feedback: I did it too little and too late. My core value is honesty in my work, so I report what failed next to what passed. My most important next step is to plan feedback moments at the start of the next case, each with a date, and to keep them.
