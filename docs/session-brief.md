# Session brief: Innovatech Case Study 3 (Fontys MA-NCA)

Start every session from this file. It holds the current state and the next step; the reasoning is in
the design spec and the detail is in the week plan.

* Design spec (build baseline): `docs/superpowers/specs/2026-11-11-cs3-design.md`
* Current plan: `docs/superpowers/plans/2026-11-11-cs3-week10.md`
* Canvas pages: `docs/brief/` · AI log: `docs/ai-usage-log.md`

## 1. Next step

**State on 2 Dec, 00:30 local.** All work is on `main`. 47 of 50 test cases pass, 3 pass in part, none fail or are
blocked (`docs/test-plan.md` §4, evidence in `docs/evidence/2026-11-29-session/`). All 26 defects are fixed
(D-19 and D-25 retested in part). Demo accounts, named after their role (2 Dec): HR 1, Developer 2, Finance 3,
IT Admin 4 (`hr@`, `developer@`, `finance@`, `it@innovatech.test`, desktops ws-1 to ws-4; HR and Finance on Windows 10, Developer and IT Admin on Ubuntu, `scripts/demo-login.sh <role>`);
Emma, James, Olivia and Liam (32-35) were offboarded on 2 Dec. Gonçalo onboards any others. vSphere: folder I544337 with
`Network` (fw01, mgmt01, srv01) and `Workstations`; ws01, ws02, attacker and all archived VMs were removed on 2 Dec.
HR portal (2 Dec): status counters, a plain-words status column and a confirmation before offboarding.
Offboarding keeps work files on srv01 for 90 days (FR-21, T-LC-15); archived VMs are purged after 3 days by mgmt01.
Explainer of the whole project: https://claude.ai/artifact/78YA5e72VHNpwCUqgmkZgZ (private). The SNS subscription is confirmed; the e-mail tests ran (inbox content to confirm by Gonçalo).
Drafts for his review: `docs/security-implementation-report.md` (five risks [to decide]) and `docs/cost-report.md`.
Platform deployed on 30 Nov 09:14 UTC. Gonçalo decided on 30 Nov: keep it running 24/7 until the delivery on 2 Dec; do not run `scripts/destroy.sh` before then.
Demo and explainer guide: https://claude.ai/artifact/MGHbhQzS2R76BtxYVSesUW (private).

**Gonçalo still has to:** write `docs/reflection.md`; fill his columns in `docs/ai-usage-log.md`; confirm the first-login approach (assumptions A1–A5 final on 30 Nov; Gonçalo removed A6 and A7).
Delivery folder: `scripts/docs/build_pack.sh` builds ~/Desktop/Innovatech CS3 (rebuild after any doc change); decide the security report §8 risks; check the
inbox for the T-LC-12 and T-MON-04 mails. **Next for the AI:** final cost figures on 2 Dec, the presentation
(Slides artifact), the combined operational documentation, the Git export.

**Design meeting with Toon (date to confirm). Bring: `docs/review-and-demo.md` (status, demo, how it
works), the Architecture Design, the AWS-icon network diagram. Then Phase 2 (spec §6 steps 4–8).**
Design meeting held 23 Nov. Feedback: (1) different privileges per account type (IT, HR, ...); (2) is user
information in a database or local; (3) show the privileges and reachability of each account type. Answered in
Architecture Design §5.4 (draft, to confirm by Gonçalo). Last updated: 2026-11-23. Repo: https://github.com/B1G77/innovatech-cs3 (private, created 18 Nov; W5 done).

Phase 1 state (18 Nov): `docs/analysis-requirements.md` and `docs/architecture-design.md` drafted (amber,
logged); network and architecture diagrams with AWS icons in a dark style (`scripts/docs/aws_diagrams.py` →
`docs/diagrams/{network-aws,architecture}.*`); all three documents rewritten with stop-slop (18 Nov).
IaC: `terraform/network` and `terraform/data` applied and persistent (VPC 10.50/16; RDS
`innovatech-cs3` PostgreSQL 18.6 gp2, deletion protection). `terraform/platform` (k3s 1 server + 2
agents) is created by `scripts/deploy.sh` and removed by `scripts/destroy.sh` after every session.
Codex reviewed the IaC once; all six findings fixed. Simplified 18 Nov (one node template, no unused
variables/outputs, 2 namespaces, one policy file, one `scripts/verify.sh`, old presentation and render
tool removed); `destroy.sh` now also stops the database, `deploy.sh` starts it. Tested 18 Nov (results in
`docs/review-and-demo.md` §2.3): 11/11 checks PASS, test row survives destroy + redeploy, deploy ~10 min
from a stopped database, destroy ~90 s; platform destroyed and database stopped afterwards. Finding: a new pod is unfiltered for ~1 s
until kube-router loads its rules (Architecture §11). Lessons: SSO expiry mid-apply left an orphan DB
subnet group (imported); a reset snap download broke a node bootstrap (retries added); the registry
was unreachable during `init` (scripts skip init when providers exist); Session Manager needs a
terminal (`script -q /dev/null`).

CS2 (repo `~/projects/innovatech-cs2`): AWS stack destroyed 18 Nov at Gonçalo's request (cost); the netlab
office VMs stay (`office` root untouched) but lost their SSM link until CS3 registers them again. On 18 Nov fw01, ws01, ws02 and srv01 had full disks (Suricata
`eve.json`, syslog flooded by Fluent Bit while AWS was down; no size-based rotation); cleared with
Gonçalo's OK, VPN and BGP up, ws01 → cloud app verified. Open: size-based logrotate in the CS2 Ansible
roles, since CS3 takes over these VMs. CS2 demo guide: `docs/demo-step-by-step.html` in the CS2 repo.

## 2. Who and when

* Gonçalo, Fontys ICT, MA-NCA, working solo. Canvas course 15952.
* Deadline: portfolio box week 13, **Wednesday 2 December 2026**.
* Assessors: LO1 Toon, LO2 Andrius, LO3 Toon, LO4 Erik (**Monday mornings only**), LO5/LO6 semester coach.
* Week-5 rubric: LO1–LO4 "Undefined" because work was not shown or explained; FeedPulse low-engagement
  warning. Only work discussed with teachers can be assessed, so each week needs a teacher contact
  logged in FeedPulse, and Gonçalo must be able to explain and change every part live.

## 3. Decisions so far

Decided by Gonçalo: **no flavor** (D1, 18 Nov; confirmed 30 Nov) ·
hybrid AWS sandbox eu-central-1 + Fontys netlab vSphere (D2) · **k3s on EC2** (D4, 18 Nov, EKS denied) ·
CS3 takes over the CS2 netlab office (D12) · no domain, CloudFront TLS with the CloudFront→ALB HTTP gap
documented (D13).

Baseline, to confirm again when each is built (D5–D9): Keycloak · Guacamole (explained in spec §4.4;
Gonçalo still deciding versus plain remote desktop) · Step Functions + SSM Run Command to a netlab
management VM · RDS PostgreSQL gp2 in a persistent root · Fluent Bit → CloudWatch, Prometheus + Grafana,
Budgets/Cost Explorer.

## 4. Sandbox probe (step 0)

Run on 2026-11-11 with `scripts/probe-sandbox.sh` (needs `aws sso login --profile Goncalo`; it creates
nothing). Full output: `docs/evidence/raw/2026-11-11-sandbox-probe.md`.

| Service | Result |
|---|---|
| **EKS** (list, create cluster, create node group) | **Denied**: explicit deny in SCP `p-vlkjseuq`, in every region tried |
| RDS PostgreSQL gp2, single-AZ and Multi-AZ | Allowed |
| RDS gp3 | Denied (SCP `p-bg731gel`): use gp2 |
| EBS gp3 | Allowed |
| Budgets (read and create), Cost Explorer, CloudFront (read and create) | Allowed |

Extended probe 2026-11-16 (`docs/evidence/raw/2026-11-16-sandbox-probe.md`): **allowed** ALB, NAT gateway,
IAM role and OIDC-provider creation, SSM hybrid activation, Secrets Manager, Step Functions, CloudTrail read.

Netlab checked 2026-11-16 (govc, login in `~/.config/claude-secrets/vsphere.env`): fw01, ws01, ws02, srv01,
attacker all powered on. Templates available: Ubuntu Desktop 24.04.3, Ubuntu Server 24.04.3,
`K3S-FiWare-DSC-Template`, MicroK8s. The four office nodes are `ConnectionLost` in SSM since 7 November
(last ping matches the CS2 stack teardown; their activations have expired), so CS3 must register them again.

Canvas checked 2026-11-16: business context, core assignments, requirements and Flavors A/B/C are
identical to the copies in `docs/brief/`. Gonçalo confirmed **Flavor A**.

Research on the build approach (Codex, 2026-11-16, partly verified) is summarised in the conversation of
that date; key verified facts: k3s enforces NetworkPolicy by default; Guacamole's OpenID extension only
authenticates (connections come from its database); SSM hybrid nodes now cost $0.05 per session and
$0.002 per Run Command call (no paid tier since 30 June 2026).

**Consequence: D4 (EKS) cannot be built.** The spec's fallback is k3s on EC2; the plan is written for
that, and Gonçalo still has to confirm it (plan decision W1) and raise it with a teacher.

Known from earlier probes (account 286439316079, CS1/CS2): allowed Lambda, Step Functions, SSM, VPN,
API Gateway, ECS; denied AWS FIS, Network Firewall, Managed Grafana, the Pricing API; RDS gp3 was
denied in CS1. No default VPC. State bucket `innovatech-tfstate-286439316079` (use keys `cs3/*`).

## 5. Way of working (every session)

1. Read this file, then the current plan task.
2. Gonçalo states the decision for the step; the AI lists options, Gonçalo picks.
3. Build in small pieces; Gonçalo explains each piece back in his own words (that becomes evidence text).
4. Capture evidence straight away in `docs/evidence/` with a draft of the 4 Portflow questions.
5. Add a row to `docs/ai-usage-log.md`.
6. Commit; **destroy the EKS stack or scale it to zero**; update sections 1 and 6 of this file.
7. One teacher contact per week, logged in FeedPulse the same day.

## 6. State of the build

| Part | State |
|---|---|
| Repo | `B1G77/innovatech-cs3` on GitHub, private; first commit 18 Nov |
| AWS | CS3 `network` + `data` persistent, database stopped between sessions; `platform` destroyed (18 Nov). CS2 AWS stack destroyed (18 Nov) |
| Netlab office | CS2 office VMs running; VPN down since the CS2 AWS side is gone (18 Nov) |
| Documents | Analysis & Requirements, Architecture Design, Review and demo: drafts (18 Nov) |
| Teacher contact week 10 | Not booked |

## 7. Things that bite (from CS1/CS2)

* Scripts call bare `aws`: `export AWS_PROFILE=Goncalo AWS_DEFAULT_REGION=eu-central-1` first.
* `GITHUB_TOKEN` in the shell is dead: `unset GITHUB_TOKEN` before `gh`.
* Wi-Fi drop during `terraform apply`: force-unlock, `terraform state push errored.tfstate`, re-apply.
* SSM hybrid nodes rotate credentials hourly; SSM commands on Ubuntu run in `dash`.
* `helm` is not installed on the Mac yet (`kubectl` is).
