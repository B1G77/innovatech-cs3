#!/usr/bin/env bash
# Identity part of a session: database roles (hr_app, keycloak) and the test employees, then
# Keycloak with realm innovatech. Secrets go from Secrets Manager (innovatech-cs3/identity,
# terraform/identity) straight into Kubernetes Secrets through pipes, never to disk.
# Runs after scripts/deploy.sh has built the cluster, the namespaces and the schema.
set -euo pipefail
cd "$(dirname "$0")/../.."
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
export KUBECONFIG=${KUBECONFIG:-$HOME/.kube/innovatech-cs3}

public_url=${PUBLIC_URL:-$(terraform -chdir=terraform/ops output -raw public_url)}  # PUBLIC_URL overrides, for tests
endpoint=$(terraform -chdir=terraform/data output -raw db_endpoint)
identity=$(aws secretsmanager get-secret-value --secret-id innovatech-cs3/identity --query SecretString --output text)

# Picks keys out of the identity secret (stdin) and prints them as an env file for kubectl.
# Arguments: pairs of ENV_NAME json_key; the key test_accounts expands to
# TEST_<ACCOUNT>_PASSWORD and TEST_<ACCOUNT>_TOTP for every test account.
env_file() {
  python3 -c '
import json, sys
s, args, env = json.load(sys.stdin), sys.argv[1:], {}
for name, key in zip(args[::2], args[1::2]):
    if key == "test_accounts":
        for account, creds in s[key].items():
            prefix = account.upper().replace("-", "_")
            env[prefix + "_PASSWORD"] = creds["password"]
            env[prefix + "_TOTP"] = creds["totp_seed"]
    else:
        env[name] = s[key]
for k, v in env.items():
    print(k + "=" + v)
' "$@"
}

# kubectl create ... --dry-run | kubectl apply: creates or updates, so a rerun is harmless.
secret_from_env() {  # secret_from_env <namespace> <name> <pairs...>; secret JSON on stdin
  local ns=$1 name=$2; shift 2
  env_file "$@" | kubectl -n "$ns" create secret generic "$name" --from-env-file=/dev/stdin \
    --dry-run=client -o yaml | kubectl apply -f - >/dev/null
}

kubectl apply -f k8s/identity/namespace.yaml
kubectl -n identity apply -f k8s/default-policies.yaml

echo "Database roles hr_app and keycloak, database keycloak, test employees..."
printf '%s' "$identity" | secret_from_env hr-portal identity-db \
  HR_APP_DB_PASSWORD hr_app_db_password KEYCLOAK_DB_PASSWORD keycloak_db_password
scripts/db-master.sh create  # the RDS master login, only while the Job runs
trap 'scripts/db-master.sh delete' EXIT
kubectl -n hr-portal delete job identity-db-init --ignore-not-found
kubectl apply -f k8s/identity/db-init.yaml
kubectl -n hr-portal wait --for=condition=complete job/identity-db-init --timeout=300s
kubectl -n hr-portal logs job/identity-db-init | sort | uniq -c
scripts/db-master.sh delete
trap - EXIT

echo "Keycloak..."
printf '%s' "$identity" | secret_from_env identity keycloak-secrets \
  KC_DB_PASSWORD keycloak_db_password KC_BOOTSTRAP_ADMIN_PASSWORD keycloak_admin_password \
  HR_PORTAL_CLIENT_SECRET hr_portal_client_secret GRAFANA_CLIENT_SECRET grafana_client_secret \
  LIFECYCLE_CLIENT_SECRET lifecycle_client_secret TEST_ACCOUNTS test_accounts
kubectl -n identity create configmap keycloak-config \
  --from-literal=KC_HOSTNAME="$public_url/auth" \
  --from-literal=KC_DB_URL="jdbc:postgresql://$endpoint:5432/keycloak?sslmode=require" \
  --from-literal=PUBLIC_URL="$public_url" \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n identity create configmap keycloak-realm --from-file=innovatech.json=k8s/identity/realm-innovatech.json \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s/identity/keycloak.yaml -f k8s/identity/ingress.yaml -f k8s/identity/network-policies.yaml

# Secret and ConfigMap changes do not restart a pod by themselves. A hash of the inputs in the
# pod template restarts Keycloak only when one of them changed.
hash=$({ printf '%s|%s|%s' "$identity" "$public_url" "$endpoint"; cat k8s/identity/realm-innovatech.json; } | shasum -a 256 | cut -c1-16)
kubectl -n identity patch deployment keycloak --type=merge \
  -p "{\"spec\":{\"template\":{\"metadata\":{\"annotations\":{\"innovatech/config-hash\":\"$hash\"}}}}}"
kubectl -n identity rollout status deployment/keycloak --timeout=600s

# The admin console signs in through realm master, which the ALB blocks on the public address.
# Its frontend URL points at the port-forward instead (runbook R7). The password stays in the pod.
kubectl -n identity exec deploy/keycloak -- sh -c 'cfg=/tmp/kcadm.config
  KC_CLI_PASSWORD="$KC_BOOTSTRAP_ADMIN_PASSWORD" /opt/keycloak/bin/kcadm.sh config credentials --config $cfg \
    --server http://localhost:8080/auth --realm master --user admin >/dev/null &&
  /opt/keycloak/bin/kcadm.sh update realms/master --config $cfg -s attributes.frontendUrl=http://localhost:8080/auth
  rc=$?; rm -f $cfg; exit $rc'
echo "Keycloak ready: $public_url/auth/realms/innovatech"
