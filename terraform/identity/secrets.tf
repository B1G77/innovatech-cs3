# Every secret of the identity part, generated here and stored only in Secrets Manager.
# scripts/deploy.d/20-identity.sh reads the secret at deploy time and pipes it into Kubernetes
# Secrets; nothing is written to disk or to Git.

locals {
  # Invented test persons (§5.4): one per account type, user name test-<type>@innovatech.test.
  test_accounts = ["test-hr", "test-developer", "test-finance", "test-it"]

  # Values that end up inside JSON files (the Keycloak realm import) or env files, so they use
  # letters and digits only: no quoting problems, still 32+ characters of entropy.
  plain_secrets = [
    "keycloak_admin_password",
    "hr_portal_client_secret",
    "grafana_client_secret",
    "lifecycle_client_secret",
    "hr_app_db_password",
    "keycloak_db_password",
  ]
}

resource "random_password" "plain" {
  for_each = toset(local.plain_secrets)
  length   = 40
  special  = false
}

resource "random_password" "test_account" {
  for_each = toset(local.test_accounts)
  length   = 24
  special  = false
}

# Keycloak stores a TOTP secret as a plain string and uses its bytes as the HMAC key; the
# authenticator app gets the base32 encoding of those bytes. Upper case letters and digits keep
# the value safe to place in the realm import. See docs/parts/identity.md.
resource "random_password" "totp_seed" {
  for_each = toset(local.test_accounts)
  length   = 20
  special  = false
  lower    = false
}

resource "aws_secretsmanager_secret" "identity" {
  name        = "innovatech-cs3/identity"
  description = "Keycloak admin, OIDC client secrets, database passwords and test accounts (CS3)."
  # A short window: the case runs for weeks, and a re-create after a mistake must not wait 30 days.
  recovery_window_in_days = 7
}

resource "aws_secretsmanager_secret_version" "identity" {
  secret_id = aws_secretsmanager_secret.identity.id
  secret_string = jsonencode(merge(
    { for k in local.plain_secrets : k => random_password.plain[k].result },
    {
      test_accounts = {
        for a in local.test_accounts : a => {
          "password"  = random_password.test_account[a].result
          "totp_seed" = random_password.totp_seed[a].result
        }
      }
    }
  ))
}
