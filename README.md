# Innovatech Case Study 3: employee lifecycle on AWS and the Fontys Netlab

Fontys ICT MA-NCA, Case Study 3. Gonçalo Garcia Queiroz Barradas.

Innovatech wants onboarding and offboarding that run by themselves and leave an audit trail. An HR employee starts onboarding in a self-service portal. AWS Step Functions then creates the Keycloak account with MFA, clones a desktop VM in the Fontys Netlab, applies the security baseline and the applications of the role, and opens a Guacamole connection to the desktop. Offboarding disables the account, cuts the desktop access and keeps the work files in an encrypted archive for 90 days.

![Architecture: services in AWS, workstations in the Fontys Netlab](docs/diagrams/architecture.png)

| Part | Where it runs |
|---|---|
| HR portal, Keycloak, Guacamole, Prometheus and Grafana | k3s on EC2 in eu-central-1: one server and two agents in two zones |
| Employees, audit log, Keycloak data | PostgreSQL on Amazon RDS |
| Entry point | CloudFront, then an Application Load Balancer, then Traefik |
| Onboarding and offboarding | AWS Step Functions with Python Lambdas |
| Office | Fontys vSphere behind fw01, joined to AWS by a site-to-site VPN; mgmt01 builds the desktops |
| Desktops | Windows 10 for HR and Finance, Ubuntu 24.04 for Developer and IT Admin |
| Logs, metrics, cost | Fluent Bit to CloudWatch, Prometheus and Grafana, AWS Budgets |

The red box in the diagram is the central directory dc01 from the design revision of 2 December (Architecture Design §5.5). I have designed it but not built it yet.

## Results

- Test plan: 50 cases, 47 pass and 3 pass in part, none fail. I found 26 defects and fixed all of them.
- `scripts/verify.sh` runs 81 checks against the live platform and must end with 81 PASS.
- Onboarding took 7 min 32 s from the request to an active account; offboarding removed the last access after 80 s.

## Repository

| Folder | What it holds |
|---|---|
| [`terraform/`](terraform) | Eight Terraform roots: `network`, `platform`, `data`, `identity`, `iam`, `lifecycle`, `ops`, `office` |
| [`k8s/`](k8s) | The Kubernetes manifests: portal, identity, desktop gateway, observability, RBAC and the default network policies |
| [`app/`](app) | The HR portal (Python) with its tests and Dockerfile |
| [`lambdas/`](lambdas) | The onboarding and offboarding steps with their tests |
| [`ansible/`](ansible) | The office: fw01, the archive server srv01, mgmt01 and the Ubuntu workstation baseline |
| [`db/`](db) | The database schema |
| [`scripts/`](scripts) | Deploy, verify and destroy, plus the helpers the runbooks use |
| [`.github/workflows/`](.github/workflows) | CI: tests and `terraform validate` on every push; only `main` pushes the portal image to ECR |
| [`docs/`](docs) | The deliverables in Markdown, the diagrams and the raw test evidence |

## Documents

| No. | Deliverable |
|---|---|
| 0 | [Start here](docs/start-here.md): the guide to the exported delivery folder, with each Canvas deliverable |
| 01 | [Analysis and Requirements](docs/analysis-requirements.md) |
| 02 | [Architecture Design](docs/architecture-design.md) |
| 03 | [Lifecycle Automation](docs/parts/automation.md) |
| 04 | [Identity Provider Configuration](docs/parts/identity.md) |
| 05 | [IAM Implementation Report](docs/parts/iam.md) |
| 06 | [Edge and Desktop Access](docs/parts/edge-and-desktop.md) |
| 07 | [API Documentation](docs/parts/api.md) |
| 08 | [Log Management Configuration](docs/parts/logging.md) |
| 09 | [Monitoring Dashboard Configuration](docs/parts/monitoring.md) |
| 10 | [Test Plan and Results](docs/test-plan.md), with the raw output in [`docs/evidence/`](docs/evidence) |
| 11 | [Security Implementation Report](docs/security-implementation-report.md) |
| 12 | [Operational Documentation and Runbooks](docs/runbooks.md) |
| 13 | [Cost Management Report](docs/cost-report.md) |
| 14 | [Licensing and Pay-per-use](docs/licensing.md) |
| 15 | [AI Usage Log](docs/ai-usage-log.md) |
| | [Portfolio per learning outcome](docs/portfolio) |

## Running it

Runbook R1 in the [runbooks](docs/runbooks.md) gives the full steps. A working session expects the persistent Terraform roots (network, data, identity, ops, iam, lifecycle, office), their secrets and a portal image in ECR to exist. Then:

```bash
scripts/deploy.sh     # builds the cluster and deploys every service on it
scripts/verify.sh     # 81 checks, prints PASS or FAIL per check
scripts/destroy.sh    # removes the cluster and the NAT gateway and stops the database; the VPN stays
```

No secret lives in this repository. Terraform generates the database, Keycloak and client passwords in AWS Secrets Manager, and the deploy scripts pipe them into Kubernetes Secrets. The k3s join token sits in SSM Parameter Store, and the deploy script generates the portal's session key once and keeps it in a Kubernetes Secret.

I used AI as an assistant for code and documents (amber zone of the Fontys AI policy). The [AI usage log](docs/ai-usage-log.md) records how.
