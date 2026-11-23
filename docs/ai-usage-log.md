# AI usage log: Innovatech Case Study 3

Canvas "AI Usage" page: AI use must be traceable (what was asked, what came back, what I did with it),
I must understand everything I submit, and **I make the decisions** (AI deciding is the red zone).
No personal data goes into prompts: test employees are invented names only.

How to keep this log: one row per piece of work, written the same day. The last two columns are
Gonçalo's and are never filled in by the AI.

Zones: **G** green (questions, feedback, research, language, organising data, inspiration) ·
**A** amber (drafting text, thinking and planning support, data analysis: needs transparency and my own contribution).

| Date | Tool | What I asked | What the AI produced | Zone | What I decided, kept or changed (Gonçalo) | Can I explain it? (Gonçalo) |
|---|---|---|---|---|---|---|
| 2026-11-11 | Claude Code (planning session) | Read the Canvas CS3 pages, help me analyse the case and propose a solution design and plan | `docs/brief/` (copies of the Canvas pages) and `docs/superpowers/specs/2026-11-11-cs3-design.md`: options and recommendations D4–D10, requirements matrix, 4-week plan | A | Chose Flavor A (D1), hybrid AWS + netlab (D2), load testing + advisory (D3), taking over the CS2 office (D12), no domain (D13). Accepted D4–D10 only as a starting baseline, to confirm per build step. *To add: my own reasons, in my words.* | |
| 2026-11-11 | Claude Code (Fable 5.2) | Start step 0: session brief, this log, probe the sandbox, write the week-10 implementation plan | `docs/session-brief.md`, this file, `scripts/probe-sandbox.sh` (read-only / cannot-succeed calls against the sandbox), `docs/superpowers/plans/2026-11-11-cs3-week10.md` | A | | |

| 2026-11-16 | Claude Code + Codex (research) | Research how to build each part given EKS is denied; check Canvas is unchanged; probe more sandbox services | Research summary with sources (key facts checked by Claude against official docs), extended probe `docs/evidence/raw/2026-11-16-sandbox-probe.md` | A | | |
| 2026-11-18 | Claude Code | Update the design with my decisions (k3s on EC2, no flavor), explain Guacamole, make a design presentation for the meeting with Toon | Revised spec, `docs/design-presentation.html` | A | Decided k3s on EC2 and no flavor myself. *To add: my reasons, and whether I keep Guacamole.* | |
| 2026-11-18 | Claude Code (Codex for the review) | Write the Phase 1 deliverables: Analysis & Requirements, Architecture Design, network diagram with AWS icons, initial IaC (network, database, k3s cluster, schema) | `docs/analysis-requirements.md`, `docs/architecture-design.md`, `docs/diagrams/network-aws.drawio/.png`, `terraform/{network,data,platform}`, `db/schema.sql`, `k8s/`, `scripts/{deploy,destroy,kubeconfig,psql,verify-foundation}.sh`; network root applied after reading the plan | Amber (writing assistance, drafted code) | _to fill in: what I checked, changed or rejected; my assumptions A1–A7_ | _to fill in_ |
| 2026-11-18 | Claude Code (Codex for an accuracy check) | Full review of what is done and missing, a demo, and a document explaining how everything works; run the tests | `docs/review-and-demo.md`; cold deploy, 9 checks, segmentation test, persistence test (destroy + redeploy) run and results recorded; the segmentation test first gave a false ALLOWED (pod-start window), fixed and recorded as a known gap; platform destroyed at the end | Amber (drafting text, test support) | _to fill in_ | _to fill in_ |
| 2026-11-18 | Claude Code (Codex for the gap analysis) | Simplify all code and the AWS environment for least cost; then analyse what is missing per learning outcome | Code simplified (one node template, fewer variables/outputs, 2 namespaces, one policy file, one `verify.sh`, old presentation/render tool removed), database stopped between sessions, CS2 AWS stack destroyed; full cycle re-tested (11/11 PASS, data kept) | Amber (code changes, analysis) | I chose: destroy CS2, stop the database between sessions, remove superseded documents, remove empty namespaces. _To add: my reasons_ | _to fill in_ |
| 2026-11-18 | Claude Code | Rewrite every written document with the stop-slop rules; redraw the diagrams in the style of my reference network diagram, with no overlapping lines or text | `docs/analysis-requirements.md`, `docs/architecture-design.md`, `docs/review-and-demo.md` rewritten (no numbers, IDs or names changed: checked by comparing them with the old versions); `docs/diagrams/network-aws.*` and the new `docs/diagrams/architecture.*` drawn by `scripts/docs/aws_diagrams.py` in a dark style with ports and requirement IDs on every flow | Amber (language, drafting) | _to fill in_ | _to fill in_ |
| 2026-11-23 | Claude Code | Turn the design-meeting feedback (privileges per account, user data in a database or local, reachability per account) into the design | Architecture Design §5.4: where user information lives, a privilege matrix and a reachability matrix per account type; MFA made the same for every account (§5.3 now matches §8) | Amber (drafting text) | _to fill in: do I agree with "central, in the database", and with IT admins reaching other desktops for support?_ | _to fill in_ |

## Open decisions the AI recommended and I still have to take

Tracked in the plan (`docs/superpowers/plans/2026-11-11-cs3-week10.md`, "Decisions for Gonçalo").
When I take one, I add a row above with my reason.
