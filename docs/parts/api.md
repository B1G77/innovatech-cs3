---
title: Innovatech Case Study 3: HR portal and API
subtitle: The portal's pages, its JSON API, sign-in and rights (Phase 3 API documentation)
author: Gonçalo Garcia Queiroz Barradas
date: 30 November 2026
---

I used AI to complement my work on this document, within the amber zone of the Fontys AI policy. I reviewed all of its output myself, and the AI usage log in docs/ai-usage-log.md records each session.

The HR portal is one Python image (`innovatech-cs3/portal`, FastAPI) with two faces: server-rendered pages for people and a JSON API for scripts. It reads and writes the `hr` database as role `hr_app`. It holds no AWS credentials: an onboarding or offboarding request writes a row, and the lifecycle poller starts the workflow (see `automation.md`).

| Environment | Namespace | URL | Database |
|---|---|---|---|
| Production | `hr-portal` | `<public_url>/` | `hr` on RDS |
| Acceptance (DTAP, FR-15) | `hr-test` | `<public_url>/test/` | None: the pages show 503, `/healthz` works |

`scripts/deploy.d/30-portal.sh` deploys the newest image to `hr-test`, checks `/test/healthz` through CloudFront, then deploys the same image digest to `hr-portal`.

## 1. Sign-in

The portal acts as a backend for the browser (BFF). It is the confidential Keycloak client `hr-portal` and uses the authorisation code flow with PKCE (S256), a `state` and a `nonce`.

1. `GET /login` sends the browser to Keycloak's public login page.
2. The user enters the e-mail address, the password and the TOTP code.
3. Keycloak sends the browser to `/callback`. The portal exchanges the code for tokens inside the cluster and checks the ID token's nonce.
4. The portal stores the user's e-mail, roles, token expiry and refresh token in one cookie. Fernet encrypts and signs the cookie, so the browser can neither read nor change it. The cookie is `HttpOnly`, `Secure` and `SameSite=Lax`.

Access tokens live 5 minutes. When one expires, the portal uses the refresh token to get a new one. Keycloak refuses the refresh once IT or the offboarding workflow disables the user, and the portal then signs the user out. `POST /logout` ends the Keycloak session too.

Forms carry a CSRF token from the session. The pages use no JavaScript, and the Content-Security-Policy allows resources from the portal itself only.

## 2. Rights (FR-14, Architecture Design 5.4)

Every request passes two checks:

1. The token (or session) carries at least one portal role: `hr-admin`, `employee` or `it-admin`.
2. The caller's row in `employees` exists and has status `active`. An offboarded employee loses access on the next request, even while an old token is still valid (NFR-12).

| Action | hr-admin (HR) | employee (developer, finance) | it-admin (IT) |
|---|---|---|---|
| Read own record | Yes | Yes | Yes |
| List all employees | Yes | 403 | Yes |
| Read another employee | Yes | 403 | Yes |
| Onboard | Yes | 403 | Yes |
| Offboard | Yes | 403 | Yes |
| Retry a failed workflow | Yes | 403 | Yes |
| Read the audit log | 403 | 403 | Yes |

The portal checks the right before it reads the request body or looks up an id. A caller without the right gets 403 and learns nothing about the input rules or about which ids exist.

## 3. JSON API

Every call needs `Authorization: Bearer <access token>` from realm `innovatech`. The portal checks the signature against Keycloak's JWKS, the issuer `<public_url>/auth/realms/innovatech`, the expiry and the audience `hr-portal`. Keycloak adds that audience only for the clients `hr-portal` and `verify`, so a token issued to Grafana or Guacamole gets 401.

| Method and path | Right | Success | Errors |
|---|---|---|---|
| `GET /api/me` | Any portal role | 200: `{"employee": {...}, "roles": [...]}` | 401, 403 |
| `GET /api/employees` | hr-admin, it-admin | 200: list of employees | 401, 403 |
| `GET /api/employees/{id}` | hr-admin, it-admin, or own id | 200: one employee | 401, 403, 404 |
| `POST /api/employees` | hr-admin, it-admin | 201: the new employee, status `onboarding` | 401, 403, 409 (e-mail exists), 422 (invalid body) |
| `POST /api/employees/{id}/offboard` | hr-admin, it-admin | 200: the employee, status `offboarding` | 401, 403, 404, 409 (status is not `active` or `failed`) |
| `POST /api/employees/{id}/retry` | hr-admin, it-admin | 200: the employee, status `onboarding` after a failed onboarding, `offboarding` after a failed offboarding | 401, 403, 404, 409 (status is not `failed`, or no failed workflow on record) |
| `GET /api/audit?limit=200` | it-admin | 200: newest audit rows first (1 to 1000) | 401, 403 |

All calls answer 503 when the database does not respond.

An employee object has the fields of table `employees`: `id`, `name`, `email`, `department`, `status`, `role`, `created_at`, `updated_at`.

The onboarding body takes four fields. The portal sets the id and the status itself and refuses any other field:

```json
{"name": "Nina Jansen", "email": "nina.jansen@innovatech.test", "department": "Finance", "role": "finance"}
```

`role` is one of `hr`, `developer`, `finance`, `it-admin`. The portal stores the e-mail address in lower case.

Each accepted request also writes one `audit_log` row in the same transaction:

| Action | Actor | Detail |
|---|---|---|
| `onboard.requested` | E-mail of the HR or IT user | `{"role", "department"}`, or `{"previous_status": "failed"}` for a retry (a retried offboarding writes `offboard.requested`) |
| `offboard.requested` | E-mail of the HR or IT user | `{"previous_status"}` |

I keep the employee's name and e-mail address out of the detail, because the employee row already holds them (data minimisation).

Each status write also sets `updated_at` to the current time. The lifecycle poller names each workflow run `onboard-<id>-<updated_at>` or `offboard-<id>-<updated_at>`. A retry therefore gets a new name, and Step Functions accepts it.

### 3.1 Example

```bash
token=$(curl -s "$URL/auth/realms/innovatech/protocol/openid-connect/token" \
  -d grant_type=password -d client_id=verify -d scope=openid \
  -d username=test-hr@innovatech.test --data-urlencode "password=$PW" -d totp=123456 | jq -r .access_token)
curl -s -H "Authorization: Bearer $token" "$URL/api/employees" | jq '.[] | {id, email, status}'
```

Client `verify` exists for scripted checks only. It allows the password grant, and Keycloak still demands the TOTP code. I keep the client off outside test sessions: `scripts/verify-client.sh on|off|status` switches it, and `scripts/verify.d/30-accounts.sh` switches it on only for the account checks.

## 4. Health and metrics

| Endpoint | Port | Reachable from | Purpose |
|---|---|---|---|
| `/healthz` | 8000 | Everyone, no sign-in | Liveness and readiness. It checks the process alone, so a database outage leaves healthy pods running |
| `/metrics` | 9100 | Prometheus pods in namespace `observability` only | Prometheus |

No Ingress routes port 9100, so the metrics stay off the internet. The Service port has the name `metrics`. The portal exports these metrics:

| Metric | Type | Labels |
|---|---|---|
| `portal_requests_total` | Counter | `path` (the route template, such as `/api/employees/{employee_id}`), `status` |
| `portal_request_seconds` | Histogram | `path` |
| `portal_onboard_requests_total` | Counter | none |
| `portal_offboard_requests_total` | Counter | none |

## 5. Logs

The portal writes one JSON object per line to stdout, with the keys `time`, `level`, `logger` and `msg` (uvicorn's server and access logs included). Fluent Bit parses the lines and masks e-mail addresses before it sends them to CloudWatch (see `logging.md`). Access log lines hold the path and the status. They hold no token.

## 6. Kubernetes

`k8s/portal/base` holds the Deployment, Service, PodDisruptionBudget and NetworkPolicies; the overlays `hr-portal` and `hr-test` add the namespace and the Ingress (`hr-test` strips `/test` with a Traefik middleware).

- Two replicas, one per zone (topology spread), and a PodDisruptionBudget of one, so a node drain or a zone loss leaves one replica serving.
- Pod Security `restricted`: user 10001, read-only root file system, all capabilities dropped, no service-account token.
- NetworkPolicies: in from Traefik on 8000 and from Prometheus on 9100; out to Keycloak on 8080 and DNS. Only `hr-portal` has `allow-db-egress` to the data subnets on 5432.
- ConfigMap `portal-config` (`PUBLIC_URL`, `BASE_PATH`, `PG*` without the password) and Secret `portal-secrets` (`OIDC_CLIENT_SECRET`, `SESSION_KEY`, `PGPASSWORD` in production only) come from the deploy step. The session key survives redeploys, so a redeploy keeps users signed in.

## 7. Build and test

```bash
cd app && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

The tests replace the database, the JWKS check and the Keycloak calls with fakes and cover the rights matrix, the sign-in round trip, session refresh, CSRF, metrics and the `/test` prefix.

GitHub Actions (`.github/workflows/ci.yml`) runs the tests, `terraform fmt -check` and `terraform validate` on every root, and builds the image on every push and pull request. On `main` it signs in to AWS as `innovatech-cs3-pipeline` through OIDC and pushes `innovatech-cs3/portal:<commit sha>` and `:latest`. ECR scans each image on push and keeps the last 10.
