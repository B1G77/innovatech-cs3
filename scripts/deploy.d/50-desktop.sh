#!/usr/bin/env bash
# Desktop part of a session start (Dara): Guacamole web and guacd in namespace desktop, database
# guacamole on the shared RDS instance, login through Keycloak.
# Needs: terraform/ops applied (Guacamole secrets, public URL), the database running (deploy.sh).
set -euo pipefail
cd "$(dirname "$0")/../.."
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
export KUBECONFIG=${KUBECONFIG:-$HOME/.kube/innovatech-cs3}
NS=desktop
DIR=k8s/desktop

public_url=$(terraform -chdir=terraform/ops output -raw public_url)
endpoint=$(terraform -chdir=terraform/data output -raw db_endpoint)
master_secret=$(terraform -chdir=terraform/data output -raw db_secret_arn)
secret() { aws secretsmanager get-secret-value --secret-id "$1" --query SecretString --output text; }

kubectl apply -f $DIR/namespace.yaml
kubectl -n $NS apply -f k8s/default-policies.yaml
kubectl apply -f $DIR/network-policies.yaml

# ---------------- database: role, database, schema, admin login ----------------
# The three secrets are piped into one short-lived Kubernetes Secret, used by the init Job and
# deleted right after it. The RDS master login never stays in the namespace.
{ secret "$master_secret"; echo; secret innovatech-cs3/guacamole-db; echo; secret innovatech-cs3/guacamole; echo; } |
  python3 -c '
import json, sys
master, db, admin = (json.loads(line) for line in sys.stdin if line.strip())
env = {"PGHOST": sys.argv[1], "PGPORT": "5432", "PGDATABASE": "hr", "PGSSLMODE": "require",
       "PGUSER": master["username"], "PGPASSWORD": master["password"],
       "GUAC_DB_PASSWORD": db["password"], "GUAC_ADMIN_USER": admin["username"], "GUAC_ADMIN_PASSWORD": admin["password"]}
print("\n".join(k + "=" + v for k, v in env.items()))
' "$endpoint" |
  kubectl -n $NS create secret generic guacamole-db-init --from-env-file=/dev/stdin --dry-run=client -o yaml |
  kubectl apply -f -
kubectl -n $NS delete job guacamole-db-init --ignore-not-found
kubectl apply -f $DIR/db-init.yaml
if ! kubectl -n $NS wait --for=condition=complete job/guacamole-db-init --timeout=300s; then
  kubectl -n $NS logs job/guacamole-db-init --all-containers || true
  kubectl -n $NS delete secret guacamole-db-init
  exit 1
fi
kubectl -n $NS logs job/guacamole-db-init -c psql
kubectl -n $NS delete secret guacamole-db-init

# ---------------- runtime settings ----------------
secret innovatech-cs3/guacamole-db |
  python3 -c 'import json,sys; s=json.load(sys.stdin); print("POSTGRESQL_HOSTNAME=" + sys.argv[1]); print("POSTGRESQL_PASSWORD" + "=" + s["password"])' "$endpoint" |
  kubectl -n $NS create secret generic guacamole-db --from-env-file=/dev/stdin --dry-run=client -o yaml |
  kubectl apply -f -
# Browser-facing Keycloak URLs; the issuer must equal the "iss" claim Keycloak puts in its tokens.
kubectl -n $NS create configmap guacamole-sso \
  --from-literal=OPENID_AUTHORIZATION_ENDPOINT="$public_url/auth/realms/innovatech/protocol/openid-connect/auth" \
  --from-literal=OPENID_ISSUER="$public_url/auth/realms/innovatech" \
  --from-literal=OPENID_REDIRECT_URI="$public_url/desktop/" \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl apply -f $DIR/guacamole.yaml
# Settings arrive as environment variables, read only at start: restart to pick up a new value.
kubectl -n $NS rollout restart deployment/guacamole
kubectl -n $NS rollout status deployment/guacd --timeout=180s
kubectl -n $NS rollout status deployment/guacamole --timeout=300s
