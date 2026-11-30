# Edge and browser desktop

This part covers the public entry point (CloudFront, load balancer, Traefik) and the browser desktop through Apache Guacamole. It implements Architecture Design §3.2, §3.3 and §6.3 (edge layer) and the requirement FR-07: after a successful baseline, an employee reaches their own desktop in the browser with single sign-on.

Code: `terraform/ops/edge.tf` (CloudFront), `terraform/platform/alb.tf` (load balancer), `terraform/ops/secrets.tf`, `k8s/desktop/`, hook `scripts/deploy.d/50-desktop.sh`, checks in `scripts/verify.d/40-ops.sh` and `50-desktop.sh`.

## The path of a request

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

Traefik is the ingress that k3s installs. `k8s/traefik-config.yaml` (a k3s `HelmChartConfig`, applied by `scripts/deploy.sh`) gives it two replicas in two zones and a disruption budget. With the chart's single replica a node drain stopped every request for up to 19 seconds (defect D-22). Its service uses `externalTrafficPolicy: Cluster`, so port 80 on any node reaches a Traefik pod on any node.

### CloudFront (persistent, `terraform/ops`)

- Price class 100: European and North American edges. The users sit in the Netherlands.
- Caching off (`Managed-CachingDisabled`). Every page depends on who is logged in, so nothing can be cached safely.
- Origin request policy `Managed-AllViewer`: CloudFront passes the browser's `Host` header (`dxxxx.cloudfront.net`) to the origin. Keycloak, Grafana and Guacamole build their redirect URLs from it. With the ALB's own host name they would send the browser to an address only CloudFront may reach.
- Origin read timeout 60 seconds, because a Keycloak login with TOTP or a Guacamole connection can take longer than the default 30.
- The origin is the variable `alb_dns`. Each session creates a new load balancer, and `scripts/deploy.sh` points CloudFront at it. Between sessions the origin is `origin.invalid`, a name that never resolves (RFC 6761). CloudFront then answers 502, and no cookie or token goes to a third party.

The distribution, and with it the public URL, outlives every session. Only its origin changes.

### Load balancer (per session, `terraform/platform`)

The ALB answers 403 itself, before anything reaches the cluster, for:

| Path | Why |
|---|---|
| `/auth/admin*` | Keycloak admin console |
| `/auth/realms/master*` | Keycloak's master realm, which holds the Keycloak administrator |
| `/metrics*`, `/test/metrics*` | Metrics endpoints. The portal serves its metrics on a separate port that Traefik does not route; the rule stops any application that adds `/metrics` to its web port from publishing it |

Admins reach these through the internal address `http://10.50.10.10` over the VPN or a Session Manager port forward. The rule is an outer layer: the Keycloak admin console still needs the Keycloak administrator's login.

Health check: `GET /healthz` through Traefik to the portal, every 15 seconds. A healthy target means the node, Traefik and the portal all answer. If both targets fail, the ALB still forwards to both (fail open), so Keycloak and Guacamole stay usable while the portal is down. The `alb-unhealthy` alarm reports it (see `monitoring.md`).

Idle timeout 300 seconds: a Guacamole desktop runs over one long WebSocket connection.

### The HTTP gap behind CloudFront

The hop from CloudFront to the load balancer is plain HTTP. An HTTPS listener on the ALB needs a certificate, and a certificate needs a domain name, which the case does not have. Three things limit the risk:

1. The traffic runs inside AWS's network, from a CloudFront edge to the eu-central-1 region.
2. Only CloudFront reaches the ALB (security group), and only this distribution gets past the listener (secret header). The header value is a 40-character random value in the Terraform state of `terraform/ops`; it never appears in Git.
3. The applications do not trust the network. Each request carries a Keycloak token, or a session cookie that the application checks against Keycloak.

The applications see `http` as the scheme (the ALB sets `X-Forwarded-Proto: http`). Keycloak, Grafana and Guacamole therefore get their public `https://` URL from configuration, not from the request.

With a domain, the fix is an ACM certificate on the ALB, an HTTPS listener and the origin protocol `https-only`.

## Browser desktop: Guacamole

### Parts

| Part | Image | Role |
|---|---|---|
| Guacamole web | `guacamole/guacamole:1.6.0` | Web application at `/desktop`: login, the list of the user's connections, the desktop in the browser |
| guacd | `guacamole/guacd:1.6.0` | Proxy that speaks RDP to the workstation and the Guacamole protocol to the web application |
| Database `guacamole` | RDS PostgreSQL (shared instance) | Users, connections and grants. They survive every cluster rebuild |

Both run in namespace `desktop` (Pod Security `baseline`, warnings at `restricted`). Both pods run as non-root with a read-only file system and no Linux capabilities, and neither gets a Kubernetes service-account token.

### Login: Keycloak single sign-on

Guacamole uses its OpenID extension with the Keycloak client `guacamole`. The extension requires the implicit flow, so the client is public: no client secret exists to leak.

1. The employee opens `<public_url>/desktop/`. Guacamole sends the browser to Keycloak (`EXTENSION_PRIORITY=openid`, so no Guacamole login form appears).
2. The employee logs in at Keycloak with password and TOTP.
3. Keycloak returns an ID token. Guacamole checks the signature with Keycloak's keys, which it fetches inside the cluster, and checks that the issuer is `<public_url>/auth/realms/innovatech`.
4. Guacamole takes the username from the `email` claim and the groups from the `groups` claim.
5. The database extension looks up that username and shows the connections granted to it.

An employee therefore sees one connection: their own workstation `ws-<id>`. The lifecycle workflow (Clara's part) creates it only after the baseline succeeded and fw01 released the workstation from quarantine (Architecture Design §6.2). Offboarding deletes the connection and the Guacamole user and ends active sessions.

### The admin account for the workflow

The database authentication stays on for one account: `lifecycle-admin`, with a 32-character random password from Secrets Manager (`innovatech-cs3/guacamole`). The lifecycle Lambdas use it with Guacamole's REST API at `http://10.50.10.10/desktop/api`, through Traefik from inside the VPC.

The database schema ships an account `guacadmin` with password `guacadmin`. The init Job renames it and sets the password from Secrets Manager at every deploy, so the default login never works and the database always matches the secret.

The extension that bans an address after failed logins is off. Behind CloudFront, all browsers arrive from a few edge addresses, and one person's typing errors would lock everyone out. Browser logins happen at Keycloak, which has its own brute-force detection.

### Database setup (`k8s/desktop/db-init.yaml`)

`scripts/deploy.d/50-desktop.sh` runs a Job at every deploy. Each step checks first, so a repeat run changes nothing:

1. As the RDS master: create the role `guacamole` and the database `guacamole` owned by it, and set the role's password from Secrets Manager (`innovatech-cs3/guacamole-db`).
2. As `guacamole`: load the schema from the same image version (`initdb.sh --postgresql`), only if the tables do not exist yet.
3. Rename `guacadmin` and set the admin password.

The hook puts the master login in a short-lived Kubernetes Secret and deletes it right after the Job. The running Guacamole pod only has the `guacamole` role's password. It connects with TLS (`POSTGRESQL_SSL_MODE=require`).

Two secrets, not one: the Lambdas may read the admin login but have no reason to see the database password.

### Network policies (`k8s/desktop/network-policies.yaml`)

| Pod | In | Out |
|---|---|---|
| guacd | Guacamole web, port 4822 | 10.10.10.0/24, port 3389 only (the office workstations) |
| Guacamole web | Traefik, port 8080 | guacd 4822; Keycloak 8080 (signing keys); the data subnets 5432 |
| init Job | nothing | the data subnets 5432 |

guacd cannot reach the internet, the cluster or the office servers, only RDP on the workstation segment. fw01 adds the device-posture gate: it lets a workstation be reached only after its baseline succeeded.

### Checks

`scripts/verify.d/50-desktop.sh` checks: Guacamole answers through CloudFront, guacd and the web pod run, the init Job completed, no master login is left in the namespace, the guacd egress policy allows exactly 10.10.10.0/24:3389, and the admin account gets a REST token (the token is revoked right after).

## Known gaps

- CloudFront → ALB over HTTP, described above.
- One replica each of Guacamole and guacd. A restart ends open desktop sessions and the user reconnects. Two replicas need sticky sessions for guacd, which is not worth it for this case.
- The secret header is static. Rotating it means a new `random_password` in `terraform/ops` and one session deploy.
