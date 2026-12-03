---
title: Innovatech Case Study 3: Edge and browser desktop
subtitle: CloudFront, the load balancer and the Guacamole desktop gateway
author: Gonçalo Garcia Queiroz Barradas
date: 30 November 2026
---

I used AI to complement my work on this document, within the amber zone of the Fontys AI policy. I reviewed all of its output myself, and the AI usage log in docs/ai-usage-log.md records each session.

I use CloudFront, the load balancer and Traefik as the public entry point, and Apache Guacamole for the desktop in the browser (Architecture Design §3.2, §3.3 and §6.3, edge layer). This meets FR-07: after a successful baseline, an employee reaches their own desktop in the browser with single sign-on.

Code: `terraform/ops/edge.tf` (CloudFront), `terraform/platform/alb.tf` (load balancer), `terraform/ops/secrets.tf`, `k8s/desktop/`, hook `scripts/deploy.d/50-desktop.sh`, checks in `scripts/verify.d/40-ops.sh` and `50-desktop.sh`.

## 1. The path of a request

```
browser --HTTPS--> CloudFront --HTTP 80 + X-Origin-Verify--> ALB --HTTP 80--> Traefik on agent1/agent2
                   (*.cloudfront.net)                        (public subnets)  (k3s service load balancer)
                                                                                 /         portal
                                                                                 /auth     Keycloak
                                                                                 /desktop  Guacamole
                                                                                 /grafana  Grafana
```

| Hop | Control |
|---|---|
| Browser → CloudFront | HTTPS with CloudFront's own certificate. HTTP requests get a redirect to HTTPS |
| CloudFront → ALB | The ALB's security group admits only CloudFront's origin-facing address list. The ALB forwards only requests that carry the secret header `X-Origin-Verify`; the rest get 403 |
| ALB → Traefik | The node security group admits port 80 only from the ALB and the lifecycle Lambdas. The ALB sends traffic to the two agents, never to the server |
| Traefik → pods | NetworkPolicy: each application namespace admits only the Traefik pods on its own port |

Traefik is the ingress that k3s installs. `k8s/traefik-config.yaml` (a k3s `HelmChartConfig`, applied by `scripts/deploy.sh`) gives it two replicas in two zones and a disruption budget. With the chart's single replica, a node drain stopped all requests for up to 19 seconds (defect D-22). Its service uses `externalTrafficPolicy: Cluster`, so port 80 on any node reaches a Traefik pod on any node.

### 1.1 CloudFront (persistent, `terraform/ops`)

- Price class 100: European and North American edges. The users sit in the Netherlands.
- Caching off (`Managed-CachingDisabled`). Each page depends on who is logged in, so CloudFront cannot cache any of them safely.
- Origin request policy `Managed-AllViewer`: CloudFront passes the browser's `Host` header (`dxxxx.cloudfront.net`) to the origin. Keycloak, Grafana and Guacamole build their redirect URLs from it. With the ALB's own host name, they would send the browser to an address that only CloudFront may reach.
- Origin read timeout 60 seconds, because a Keycloak login with TOTP or a Guacamole connection can take longer than the default 30.
- The origin is the variable `alb_dns`. Each session creates a new load balancer, and `scripts/deploy.sh` points CloudFront at it. Between sessions the origin is `origin.invalid`, a name that never resolves (RFC 6761). CloudFront then answers 502, and no cookie or token goes to a third party.

The distribution, and with it the public URL, outlives each session. Only its origin changes.

### 1.2 Load balancer (per session, `terraform/platform`)

The ALB answers 403 itself, before anything reaches the cluster, for:

| Path | Why |
|---|---|
| `/auth/admin*` | Keycloak admin console |
| `/auth/realms/master*` | Keycloak's master realm, which holds the Keycloak administrator |
| `/metrics*`, `/test/metrics*` | Metrics endpoints. The portal serves its metrics on a separate port that Traefik does not route; the rule stops any application that adds `/metrics` to its web port from publishing it |

Admins reach these paths through the internal address `http://10.50.10.10` over the VPN or a Session Manager port forward. The rule is an outer layer: the Keycloak admin console still needs the Keycloak administrator's login.

Health check: `GET /healthz` through Traefik to the portal, every 15 seconds. A healthy target means the node, Traefik and the portal all answer. If both targets fail, the ALB still forwards to both (fail open), so Keycloak and Guacamole stay usable while the portal is down. The `alb-unhealthy` alarm reports it (see `monitoring.md`).

Idle timeout 300 seconds: a Guacamole desktop runs over one long WebSocket connection.

### 1.3 The HTTP gap behind CloudFront

The hop from CloudFront to the load balancer is plain HTTP. An HTTPS listener on the ALB needs a certificate, a certificate needs a domain name, and the case has no domain. Three things limit the risk:

1. The traffic runs inside AWS's network, from a CloudFront edge to the eu-central-1 region.
2. Only CloudFront reaches the ALB (security group), and only this distribution gets past the listener (secret header). The header value is a 40-character random value in the Terraform state of `terraform/ops`; it never appears in Git.
3. The applications do not trust the network. Each request carries a Keycloak token, or a session cookie that the application checks against Keycloak.

The applications see `http` as the scheme (the ALB sets `X-Forwarded-Proto: http`). Keycloak, Grafana and Guacamole read their public `https://` URL from configuration for that reason, instead of from the request.

With a domain, the fix is an ACM certificate on the ALB, an HTTPS listener and the origin protocol `https-only`.

## 2. Browser desktop: Guacamole

### 2.1 Parts

| Part | Image | Role |
|---|---|---|
| Guacamole web | `guacamole/guacamole:1.6.0` | Web application at `/desktop`: login, the list of the user's connections, the desktop in the browser |
| guacd | `guacamole/guacd:1.6.0` | Proxy that speaks RDP to the workstation and the Guacamole protocol to the web application |
| Database `guacamole` | RDS PostgreSQL (shared instance) | Users, connections and grants. They survive each cluster rebuild |

Both run in namespace `desktop` (Pod Security `baseline`, warnings at `restricted`). Both pods run as non-root with a read-only file system and no Linux capabilities, and neither gets a Kubernetes service-account token.

### 2.2 Login: Keycloak single sign-on

Guacamole uses its OpenID extension with the Keycloak client `guacamole`. The extension requires the implicit flow, so the client is public, and no client secret exists that could leak.

1. The employee opens `<public_url>/desktop/`. Guacamole sends the browser to Keycloak (`EXTENSION_PRIORITY=openid`, so no Guacamole login form appears).
2. The employee logs in at Keycloak with password and TOTP.
3. Keycloak returns an ID token. Guacamole checks the signature with Keycloak's keys, which it fetches inside the cluster, and checks that the issuer is `<public_url>/auth/realms/innovatech`.
4. Guacamole takes the username from the `email` claim and the groups from the `groups` claim.
5. The database extension looks up that username and shows the connections granted to it.

An employee sees one connection: their own workstation `ws-<id>`. The lifecycle workflow creates it only after the baseline succeeded and fw01 released the workstation from quarantine (Architecture Design §6.2). Offboarding deletes the connection and the Guacamole user and ends active sessions.

### 2.3 The admin account for the workflow

The database authentication stays on for one account: `lifecycle-admin`, with a 32-character random password from Secrets Manager (`innovatech-cs3/guacamole`). The lifecycle Lambdas use it with Guacamole's REST API at `http://10.50.10.10/desktop/api`, through Traefik from inside the VPC.

The database schema ships an account `guacadmin` with password `guacadmin`. At each deploy, the init Job renames it and sets the password from Secrets Manager, so the default login never works and the database matches the secret.

I turned off the extension that bans an address after failed logins. Behind CloudFront, all browsers arrive from a few edge addresses, and one person's typing errors would lock everyone out. Browser logins happen at Keycloak, which has its own brute-force detection.

### 2.4 Database setup (`k8s/desktop/db-init.yaml`)

`scripts/deploy.d/50-desktop.sh` runs a Job at each deploy. Each step checks first, so a repeat run changes nothing:

1. As the RDS master: create the role `guacamole` and the database `guacamole` owned by it, and set the role's password from Secrets Manager (`innovatech-cs3/guacamole-db`).
2. As `guacamole`: load the schema from the same image version (`initdb.sh --postgresql`), only if the tables do not exist yet.
3. Rename `guacadmin` and set the admin password.

The hook puts the master login in a short-lived Kubernetes Secret and deletes it right after the Job. The running Guacamole pod has only the `guacamole` role's password. It connects with TLS (`POSTGRESQL_SSL_MODE=require`).

I keep the two logins in two secrets: the Lambdas may read the admin login but have no reason to see the database password.

### 2.5 Network policies (`k8s/desktop/network-policies.yaml`)

| Pod | In | Out |
|---|---|---|
| guacd | Guacamole web, port 4822 | 10.10.10.0/24, port 3389 only (the office workstations) |
| Guacamole web | Traefik, port 8080 | guacd 4822; Keycloak 8080 (signing keys); the data subnets 5432 |
| init Job | nothing | the data subnets 5432 |

guacd can reach RDP on the workstation segment and nothing else: no internet, no cluster, no office servers. fw01 adds the device-posture gate and lets a workstation be reached only after its baseline succeeded.

### 2.6 Checks

`scripts/verify.d/50-desktop.sh` checks that Guacamole answers through CloudFront, that guacd and the web pod run, and that the init Job completed. It also checks that no master login is left in the namespace, that the guacd egress policy allows exactly 10.10.10.0/24:3389, and that the admin account gets a REST token (the script revokes the token right after).

## 3. Known gaps

- CloudFront → ALB over HTTP, described above.
- One replica each of Guacamole and guacd. A restart ends open desktop sessions and the user reconnects. Two replicas need sticky sessions for guacd, which I judged not worth it for this case.
- The secret header is static. A rotation needs a new `random_password` in `terraform/ops` and one session deploy.
