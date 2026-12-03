---
title: Innovatech Case Study 3: Identity provider configuration
subtitle: Keycloak: realm, groups, roles, MFA and clients
author: Gonçalo Garcia Queiroz Barradas
date: 30 November 2026
---

I used AI to complement my work on this document, within the amber zone of the Fontys AI policy. I reviewed all of its output myself, and the AI usage log in docs/ai-usage-log.md records each session.

I chose Keycloak 26.8.2 as the one identity provider for the portal, the desktops (Guacamole) and Grafana (Architecture Design 5.3). It runs in namespace `identity` and keeps its data in database `keycloak` on the same RDS instance as `hr`. A cluster rebuild keeps all users, password hashes, TOTP secrets and sessions.

## 1. Realm `innovatech`

`k8s/identity/realm-innovatech.json` defines the realm. Keycloak imports it on its first start (`--import-realm`) and skips the import when the realm exists. The lifecycle workflow creates users at run time, and a redeploy must not delete them. To change a client or a realm setting after the first import, use the admin console or the admin REST API, and update the JSON file as well.

| Setting | Value | Why |
|---|---|---|
| User name | The e-mail address | One identifier across portal, desktop and HR record |
| Self-registration | Off | HR onboarding is the only way in |
| Access token lifetime | 5 minutes | An offboarded user loses access within one token lifetime (NFR-12) |
| SSO session | 30 minutes idle, 10 hours maximum | One working day |
| Password policy | 12 characters, not the user name or e-mail | |
| Brute-force protection | 10 failures, then a growing wait (up to 15 minutes); no permanent lockout | A script with a wrong code cannot lock a test account for good |
| TOTP | SHA-1, 6 digits, 30 seconds, a code works once | Works with every authenticator app |
| Events | Login and admin events kept 7 days | Audit trail (P3-01) |

### 1.1 Groups and roles

| Group | Realm roles | Portal rights |
|---|---|---|
| `hr` | `hr-admin`, `employee` | List all, onboard, offboard |
| `developer` | `employee` | Own record |
| `finance` | `employee` | Own record |
| `it-admin` | `it-admin`, `employee` | Everything plus the audit log; Grafana Admin |

The group name equals the `role` value in table `employees`, so the workflow puts a new user in the group that matches the HR record.

### 1.2 MFA (NFR-04)

All accounts use TOTP. The realm's default required actions for a new user are UPDATE_PASSWORD and CONFIGURE_TOTP: at the first sign-in, the user sets a password and scans the QR code. After that, the browser flow and the direct-grant flow ask for the code at each sign-in.

## 2. Clients

| Client | Type | Flow | Used by |
|---|---|---|---|
| `hr-portal` | Confidential | Authorisation code + PKCE (S256) | The portal (BFF). Redirect URIs `<public_url>/callback` and `<public_url>/test/callback`. An audience mapper adds `hr-portal` to its access tokens |
| `grafana` | Confidential | Authorisation code + PKCE | Grafana. Redirect URI `<public_url>/grafana/login/generic_oauth`. Claims `roles` (realm roles) and `groups` (short group names) in the ID token, access token and userinfo; Grafana makes role `it-admin` an Admin and refuses everyone else |
| `guacamole` | Public | Implicit | The Guacamole OpenID extension, which supports only this flow. Redirect URI `<public_url>/desktop/`. Claim `groups` in the ID token |
| `lifecycle` | Confidential | Client credentials only | The onboarding and offboarding Lambdas. Its service account has `manage-users` and `view-users` in `realm-management` |
| `verify` | Public | Password grant only | `scripts/verify.d/30-accounts.sh`. It still requires the TOTP code, and it adds audience `hr-portal` so the portal accepts its tokens |

Each redirect URI is an exact address, except where the client itself requires otherwise. The portal refuses tokens without audience `hr-portal`.

The `verify` client is off outside test sessions. `scripts/verify-client.sh on|off|status` switches it with kcadm inside a Keycloak pod. `scripts/verify.d/30-accounts.sh` switches it on for the account checks and off again, and `scripts/verify.sh` has a check that fails if it stays on. For a direct-grant login by hand, for example a load test, run `scripts/verify-client.sh on` first and `scripts/verify-client.sh off` afterwards.

## 3. Test accounts

Four invented persons, one per account type (Architecture Design 5.4):

| User name | Group | `employees` row |
|---|---|---|
| `test-hr@innovatech.test` | `hr` | Test HR, Human Resources, `active` |
| `test-developer@innovatech.test` | `developer` | Test Developer, Engineering, `active` |
| `test-finance@innovatech.test` | `finance` | Test Finance, Finance, `active` |
| `test-it@innovatech.test` | `it-admin` | Test IT, IT, `active` |

The realm import gives each account a password and a TOTP credential, so a script can sign in without a person who scans a QR code. `scripts/deploy.d/20-identity.sh` adds the four `employees` rows (insert if missing, so a redeploy never resets a row someone changed).

Keycloak stores the TOTP seed as a plain string and uses its bytes as the HMAC key. `scripts/verify.d/30-accounts.sh` computes the code the same way (RFC 6238). To add a test account to an authenticator app, encode the seed in base32 first:

```bash
python3 -c 'import base64,sys; print(base64.b32encode(sys.argv[1].encode()).decode())' "<totp_seed>"
```

`scripts/verify.sh` signs in each account through the public URL and checks each row of the portal rights table: the allowed calls pass, and the forbidden ones get 401 or 403. For the calls that would change data, the script uses input that passes the rights check but changes nothing (an empty onboarding form, an employee id that does not exist).

## 4. Where the secrets live

| Secret | Stored in | Reaches |
|---|---|---|
| Keycloak admin password | Secrets Manager `innovatech-cs3/identity`, key `keycloak_admin_password` | Secret `keycloak-secrets` (bootstrap admin `admin`, created on the first start only) |
| Client secrets `hr_portal_client_secret`, `grafana_client_secret`, `lifecycle_client_secret` | Same secret | `keycloak-secrets`; the portal's `portal-secrets`; Grafana and the Lambdas read their own |
| Database passwords `hr_app_db_password`, `keycloak_db_password` | Same secret | `identity-db` (role set-up job), `keycloak-secrets`, `portal-secrets` (production only) |
| Test account passwords and TOTP seeds | Same secret, key `test_accounts` | `keycloak-secrets` (realm import), and `verify.sh` reads them directly |
| Users' passwords and TOTP secrets | Database `keycloak` (hashed passwords) | Keycloak only |

Terraform (`terraform/identity`, a persistent root) generates each value with `random_password`: 40 letters and digits for the service secrets, 24 for the test passwords, 20 upper-case letters and digits for the TOTP seeds. The deploy step reads the secret and pipes it into Kubernetes Secrets; no value touches the disk or Git. The realm file holds `${ENV}` placeholders, and Keycloak fills them from the Secret's environment variables at import time.

The same root holds the ECR repository `innovatech-cs3/portal`, the GitHub OIDC provider and the role `innovatech-cs3-pipeline`. GitHub workflows of repository `B1G77/innovatech-cs3` may assume that role. The role may push images to that one repository and nothing else.

## 5. Network and URLs

| Who | Reaches Keycloak at |
|---|---|
| Browsers | `<public_url>/auth` through CloudFront, the ALB and Traefik |
| Lifecycle Lambdas | `http://10.50.10.10/auth` (Traefik on the server node) |
| Portal, Grafana, Guacamole (back channel) | `http://keycloak.identity.svc.cluster.local:8080/auth` |
| Admins (console) | `kubectl -n identity port-forward svc/keycloak 8080`, then `http://localhost:8080/auth/admin/` |

Keycloak's host name is fixed to `<public_url>/auth`, so each token carries the public issuer, whichever address the caller used. TLS ends at CloudFront, and the ALB and Traefik speak HTTP. A Traefik middleware sets `X-Forwarded-Proto: https` on `/auth`, so Keycloak knows the viewer used HTTPS. The ALB answers 403 for `/auth/admin*` and `/auth/realms/master*`.

NetworkPolicies in `identity` (on top of default-deny and DNS) let in Traefik, the portal pods of `hr-portal` and `hr-test`, Grafana and Guacamole on port 8080, and Prometheus on the management port 9000 (health and metrics). Keycloak connects to the data subnets on 5432 with TLS (`sslmode=require`) and to the other Keycloak pod on the cluster ports.

## 6. Database roles

`k8s/identity/db-init.yaml` runs as a Job with the RDS master login at each deploy. `scripts/db-master.sh` puts that login in the Secret `hr-portal/db-master` for the run and deletes it after, so no master copy stays in the cluster. Each statement is idempotent.

| Role | Rights |
|---|---|
| `hr_app` | CONNECT on `hr`; SELECT, INSERT, UPDATE on `employees`; SELECT, INSERT on `audit_log`; the two id sequences. No DELETE, so the audit log stays append-only |
| `keycloak` | Owns database `keycloak`; nothing in `hr` |

The Job also revokes CONNECT on both databases from PUBLIC, so each role reaches only its own database.

## 7. Availability

Keycloak runs two replicas, one in each zone (defect D-10: with one replica, a node drain stopped all sign-ins for about two minutes). The replicas form one Infinispan cache cluster (`KC_CACHE=ispn`) and find each other through a table in the `keycloak` database (`KC_CACHE_STACK=jdbc-ping`), so they need no Kubernetes API access or multicast. NetworkPolicies admit only the other Keycloak pod on the JGroups ports 7800 and 57800. A disruption budget (`minAvailable: 1`) keeps one replica during a drain. A rolling update replaces one pod at a time without a third pod, because the agents have 4 GiB each and Keycloak needs about 700 MiB. User sessions also live in the database, so the loss of a replica signs nobody out. In T-FAIL-02 a drain caused no failed sign-in.
