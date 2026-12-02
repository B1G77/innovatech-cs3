#!/usr/bin/env bash
# HR portal: deploys the newest image from ECR to hr-test (acceptance), smoke-tests it through
# the public URL, then deploys the same image digest to hr-portal (production) (FR-15, DTAP).
# Override the image with PORTAL_TAG=<git sha>. Runs after 20-identity.sh.
set -euo pipefail
cd "$(dirname "$0")/../.."
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
export KUBECONFIG=${KUBECONFIG:-$HOME/.kube/innovatech-cs3}
registry=286439316079.dkr.ecr.eu-central-1.amazonaws.com
repo=innovatech-cs3/portal

public_url=${PUBLIC_URL:-$(terraform -chdir=terraform/ops output -raw public_url)}  # PUBLIC_URL overrides, for tests
endpoint=$(terraform -chdir=terraform/data output -raw db_endpoint)
identity=$(aws secretsmanager get-secret-value --secret-id innovatech-cs3/identity --query SecretString --output text)

# Deploy by digest: test and production run exactly the same bytes, even if "latest" moves.
digest=$(aws ecr describe-images --repository-name "$repo" --image-ids imageTag="${PORTAL_TAG:-latest}" \
  --query 'imageDetails[0].imageDigest' --output text)
image="$registry/$repo@$digest"
echo "Portal image: $image (tag ${PORTAL_TAG:-latest})"

deploy() {  # deploy <namespace> <base path>
  local ns=$1 base_path=$2 session_key with_db=no
  [ "$ns" = hr-portal ] && with_db=yes  # hr-test has no database access (verify.sh checks it)

  # ECR tokens last 12 hours, so every deploy refreshes the pull secret.
  aws ecr get-login-password | python3 -c '
import base64, json, sys
auth = base64.b64encode(("AWS:" + sys.stdin.read().strip()).encode()).decode()
print(json.dumps({"auths": {sys.argv[1]: {"auth": auth}}}))' "$registry" |
    kubectl -n "$ns" create secret generic ecr-pull --type=kubernetes.io/dockerconfigjson \
      --from-file=.dockerconfigjson=/dev/stdin --dry-run=client -o yaml | kubectl apply -f - >/dev/null

  local config=(--from-literal=PUBLIC_URL="$public_url" --from-literal=BASE_PATH="$base_path")
  [ $with_db = yes ] && config+=(--from-literal=PGHOST="$endpoint" --from-literal=PGPORT=5432
    --from-literal=PGDATABASE=hr --from-literal=PGUSER=hr_app --from-literal=PGSSLMODE=require
    --from-literal=HIDDEN_ACCOUNTS=test-hr@innovatech.test,test-developer@innovatech.test,test-finance@innovatech.test,test-it@innovatech.test)
  kubectl -n "$ns" create configmap portal-config "${config[@]}" --dry-run=client -o yaml | kubectl apply -f -

  # Keep the session key across deploys, so a redeploy does not sign everybody out.
  session_key=$(kubectl -n "$ns" get secret portal-secrets -o jsonpath='{.data.SESSION_KEY}' 2>/dev/null | base64 -d || true)
  [ -n "$session_key" ] || session_key=$(python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())')
  printf '%s' "$identity" | python3 -c '
import json, sys
s = json.load(sys.stdin)
env = {"OIDC_CLIENT_SECRET": s["hr_portal_client_secret"], "SESSION_KEY": sys.argv[1]}
if sys.argv[2] == "yes":
    env["PGPASSWORD"] = s["hr_app_db_password"]
for k, v in env.items():
    print(k + "=" + v)' "$session_key" "$with_db" |
    kubectl -n "$ns" create secret generic portal-secrets --from-env-file=/dev/stdin \
      --dry-run=client -o yaml | kubectl apply -f - >/dev/null

  kubectl kustomize "k8s/portal/$ns" | sed "s|PORTAL_IMAGE|$image|" | kubectl apply -f -
  local hash
  hash=$(printf '%s|%s|%s|%s' "$identity" "$public_url" "$endpoint" "$session_key" | shasum -a 256 | cut -c1-16)
  kubectl -n "$ns" patch deployment portal --type=merge \
    -p "{\"spec\":{\"template\":{\"metadata\":{\"annotations\":{\"innovatech/config-hash\":\"$hash\"}}}}}"
  kubectl -n "$ns" rollout status deployment/portal --timeout=300s
}

smoke() {  # smoke <url>: the full public path (CloudFront, ALB, Traefik, portal)
  for _ in $(seq 1 12); do
    curl -fsS --max-time 5 "$1" | grep -q '"ok"' && { echo "Smoke test passed: $1"; return 0; }
    sleep 5
  done
  echo "Smoke test failed: $1" >&2
  return 1
}

deploy hr-test /test
smoke "$public_url/test/healthz"
deploy hr-portal ""
smoke "$public_url/healthz"
echo "Portal: $public_url/  (acceptance: $public_url/test/)"
