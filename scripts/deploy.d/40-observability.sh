#!/usr/bin/env bash
# Observability part of a session start (Dara): Fluent Bit to CloudWatch, then Prometheus, Grafana
# and Alertmanager (kube-prometheus-stack), the dashboards and the portal alerts.
# Needs: terraform/ops applied (log groups, public URL), terraform/identity applied (Grafana client
# secret). Idempotent: every step is apply or upgrade --install.
set -euo pipefail
cd "$(dirname "$0")/../.."
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
export KUBECONFIG=${KUBECONFIG:-$HOME/.kube/innovatech-cs3}
NS=observability
DIR=k8s/observability
CHART_VERSION=93.4.1
CHART_SHA256=cfddb322e54c43ec947b1592f134219bb5f60e503c60b665a87279c1c5d965e0 # digest in the chart repo index

public_url=$(terraform -chdir=terraform/ops output -raw public_url)

kubectl apply -f $DIR/namespace.yaml
kubectl -n $NS apply -f k8s/default-policies.yaml
kubectl apply -f $DIR/network-policies.yaml

# ---------------- Fluent Bit ----------------
# Fail early with a clear message instead of a crash-looping DaemonSet: the groups come from
# terraform/ops and the node role cannot create them.
for group in containers nodes k3s-audit; do
  [ "$(aws logs describe-log-groups --log-group-name-prefix "/innovatech-cs3/$group" \
      --query "length(logGroups[?logGroupName=='/innovatech-cs3/$group'])" --output text)" = 1 ] ||
    { echo "Log group /innovatech-cs3/$group is missing: apply terraform/ops first" >&2; exit 1; }
done
kubectl -n $NS create configmap fluent-bit \
  --from-file=fluent-bit.yaml=$DIR/fluent-bit.yaml --from-file=mask-emails.lua=$DIR/mask-emails.lua \
  --dry-run=client -o yaml | kubectl apply -f -
# A changed config restarts the pods; an unchanged one leaves them alone.
config_hash=$(cat $DIR/fluent-bit.yaml $DIR/mask-emails.lua | shasum -a 256 | cut -c1-16)
sed "s/set-by-deploy/$config_hash/" $DIR/fluent-bit-daemonset.yaml | kubectl apply -f -
kubectl -n $NS rollout status daemonset/fluent-bit --timeout=180s

# ---------------- Grafana login secret ----------------
# Read from Secrets Manager and piped into the cluster: never on disk, never in a process list.
aws secretsmanager get-secret-value --secret-id innovatech-cs3/identity --query SecretString --output text |
  python3 -c 'import json,sys; print("client_secret=" + json.load(sys.stdin)["grafana_client_secret"])' |
  kubectl -n $NS create secret generic grafana-oauth --from-env-file=/dev/stdin --dry-run=client -o yaml |
  kubectl apply -f -

# ---------------- dashboards ----------------
for file in $DIR/dashboards/*.json; do
  kubectl -n $NS create configmap "dashboard-$(basename "$file" .json)" --from-file="$file" \
    --dry-run=client -o yaml | kubectl label --local -f - grafana_dashboard=1 -o yaml | kubectl apply -f -
done

# ---------------- kube-prometheus-stack ----------------
# The chart is fetched over IPv4 and checked against its published digest: helm's own download
# fails on networks with broken IPv6, and the digest pins the exact bytes, not only the version.
chart_dir=$(mktemp -d)
trap 'rm -rf "$chart_dir"' EXIT
chart=$chart_dir/kube-prometheus-stack-$CHART_VERSION.tgz
curl -4 -fsSL --retry 3 -o "$chart" \
  "https://github.com/prometheus-community/helm-charts/releases/download/kube-prometheus-stack-$CHART_VERSION/kube-prometheus-stack-$CHART_VERSION.tgz"
echo "$CHART_SHA256  $chart" | shasum -a 256 -c - >/dev/null || { echo "Chart digest mismatch" >&2; exit 1; }

realm="$public_url/auth/realms/innovatech/protocol/openid-connect"
helm upgrade --install kps "$chart" --namespace $NS \
  --values $DIR/kube-prometheus-stack-values.yaml --values - --wait --timeout 10m <<EOF
grafana:
  grafana.ini:
    server:
      root_url: "$public_url/grafana"
    auth.generic_oauth:
      auth_url: "$realm/auth"
    auth:
      signout_redirect_url: "$realm/logout?client_id=grafana&post_logout_redirect_uri=$public_url/grafana/login"
EOF

# CRDs exist now that the chart is installed.
kubectl apply -f $DIR/portal-monitoring.yaml
kubectl -n $NS get pods -o wide
