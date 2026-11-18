# Core assignments - CS3-MA-NCA

Source: Canvas course 15952, copied 2026-11-11.

Your primary objective for this 4-week period is to design, implement, and document an integrated solution for Innovatech Solutions that automates key employee lifecycle processes. You can provide a user-facing self-service portal deployed on a container platform or any other 3-tier application running on containers. This solution must be built upon a platform of your choice, adhere to Zero Trust security principles, and demonstrate effective cost management. Furthermore you provide a automaticly generated digital working environment (e.g. VM, VDI) for a new employee. Based on the role of the new employee you take care of delivering the right applications in the working environment (e.g. for role1 application 1 is available and application 2 not, for role 2 application 1 is not available but application 2 is).

You may continue to build upon the Infrastructure as Code (IaC) and potential CI/CD practices established in period 1 and/or 2.

Key Phases & Deliverables:

Phase 1: Analysis, Design, and Foundation

Process & Requirements Analysis:

Document the current (assumed) employee onboarding/offboarding processes at Innovatech.

Detail the functional and non-functional requirements for the automated lifecycle processes and the self-service portal.

Cloud & container Architecture Design:

Design the container platform setup (managed service, node pools, networking, storage classes).

Design the identity and access management strategy (cloud identity provider, RBAC for backend and end-user platforms).

Outline the Zero Trust Architecture application for this solution (micro-segmentation, identity-centric controls).

Database Implementation for onboarding management:

Design simple employee data storage using a RDBMS (PostgreSQL/MySQL) or DynamoDB

Set up Basic employee table: ID, Name, Email, Department, Status, Role

Make sure data is persisted after the stack redeployment

Initial Planning & Setup:

Begin implementing core networking, IAM roles, policies and deploying the container platform using IaC.

Deliverables:Analysis & Requirements Document, Architecture Design Document (including zero trust architecture, IAM, design), Initial IaC Scripts (containers, Database provisioning).

Phase 2: Employee Lifecycle Automation

Automation Implementation:

Develop scripts/workflows to automate user provisioning (account creation in the cloud identity provider, group memberships, basic application access).

Develop scripts/workflows for user de-provisioning.

Develop scripts/workflows for enrolling a working environment with appications.

Implement device enrollment procedures and apply baseline security configurations and application deployment policies to endpoints.

Identity & Access Management:

Configure the chosen cloud identity provider.

Implement RBAC roles and assignments for managing cloud resources and for end-user access to platforms/applications.

Documentation & Version Control:

Document the implemented automation flows, IAM configurations, and endpoint management setup.

Ensure all scripts and configurations are stored in a Git repository.

Deliverables:Implemented Onboarding/Offboarding Automation Scripts (functional prototype), Configured Identity Provider, Device Management Configuration, IAM Implementation Report, Updated Git Repository, Reflection on planning and progress.

Phase 3: Self-Service Portal or alternative container application

Container Deployment:

Define container orchestration resources (workloads, networking, storage, and ingress) to deploy the application in a containerized environment.

If you choose flavor B, deploy a HR portal to your container platform or alternatively a 3-tier web (HR) application.

Logging

Set up log parsing and aggregation for the portal application and services.

Deliverables:Functional Self-Service Portal (MVP) running on a container platform, orchestration files, API Documentation (if applicable), Log Management Configuration Document, Updated Git Repository.

Phase 4: Testing, Security, Operations & Final Handover

Testing & Validation:

Develop and execute a test plan covering employee lifecycle automation and self-service portal functionality.

Log in as user and test applications

Perform basic "design for failure" tests on the HRM-application (e.g., pod/node failure, database failover).

Security Hardening & Monitoring:

Implement endpoint security measures on test devices.

Refine and implement micro-segmentation rules.

Set up monitoring dashboards (extending Period 1 work) for the container platform and the self-service application, including key performance indicators and alerts.

Documentation & Presentation:

Create comprehensive operational documentation:

System architecture overview.

Runbooks for common administrative tasks (e.g., troubleshooting portal issues, managing K8s resources).

Security configuration guide.

Final cost management report.

Prepare and deliver a final presentation summarizing the project, key decisions, challenges, and how all requirements were met.

Ensure all code, IaC scripts, and documentation are finalized in the Git repository.

Reflection:

Individually reflect on your learning, the project process, teamwork, and the application of HBO-i competencies.

Deliverables:Test Plan & Results, Security Implementation Report (Endpoint, Micro-segmentation), Monitoring Dashboard Configuration, Final Operational Documentation, Final Cost Management Report, exported Git Repository, Individual Reflection Document.

General Requirements throughout the project:

Planning & Reflection:Regularly reflect on your progress, challenges, and how you are applying the HBO-i competencies.

Professionalism:Adhere to deadlines, communicate clearly, and produce high-quality deliverables.

Cloud Choice:You are free to choose a major public cloud provider (AWS, Azure, GCP, Infralab) or a simulated private cloud environment that supports the required services (Kubernetes, Identity Management, etc.). Justify your choice.
