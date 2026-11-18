#!/usr/bin/env bash
# Gets the cluster's kubeconfig from the k3s server over Systems Manager and opens a tunnel to the
# API on localhost:6443. The API has no public address; who may open this tunnel is an IAM
# permission (ssm:StartSession), so cloud RBAC decides who reaches Kubernetes at all.
# The kubeconfig travels over a Session Manager channel, not Run Command, so no copy of the
# admin credential stays in the SSM command history.
#   scripts/kubeconfig.sh          fetch + open the tunnel in the background
#   export KUBECONFIG=~/.kube/innovatech-cs3
set -euo pipefail
cd "$(dirname "$0")/.."
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
KCFG="$HOME/.kube/innovatech-cs3"
TUNNEL="AWS-StartPortForwardingSession.*6443"  # matches the aws process and its session-manager-plugin

server=$(terraform -chdir=terraform/platform output -raw server_instance_id)

mkdir -p "$HOME/.kube"
umask 077
# The Session Manager plugin needs a terminal; "script" gives it one when this runs from a pipeline.
script -q /dev/null aws ssm start-session --target "$server" --document-name AWS-StartNonInteractiveCommand \
  --parameters 'command=["sudo cat /etc/rancher/k3s/k3s.yaml"]' < /dev/null 2>/dev/null |
  tr -d '\r' | sed -n '/^apiVersion:/,/client-key-data:/p' > "$KCFG.tmp"  # drop the session banner lines
grep -q "client-key-data" "$KCFG.tmp" || { rm -f "$KCFG.tmp"; echo "k3s.yaml not readable yet; is the server up?" >&2; exit 1; }
sed 's/: default$/: innovatech-cs3/' "$KCFG.tmp" > "$KCFG" && rm -f "$KCFG.tmp"
echo "kubeconfig: $KCFG (server https://127.0.0.1:6443)"

# Exactly one tunnel: stop an old one, then start a new one.
pkill -f "$TUNNEL" || true; sleep 1
if nc -z 127.0.0.1 6443 2>/dev/null; then echo "port 6443 is already in use by another program" >&2; exit 1; fi
nohup aws ssm start-session --target "$server" --document-name AWS-StartPortForwardingSession \
  --parameters portNumber=6443,localPortNumber=6443 > /tmp/innovatech-cs3-tunnel.log 2>&1 &
tunnel=$!
for _ in $(seq 1 30); do
  kill -0 "$tunnel" 2>/dev/null || break
  if kubectl --kubeconfig "$KCFG" get --raw=/readyz >/dev/null 2>&1; then echo "tunnel open: localhost:6443 -> k3s API (ready)"; exit 0; fi
  sleep 1
done
pkill -f "$TUNNEL" || true  # never leave a half-open tunnel behind
echo "tunnel did not open or the API did not answer; see /tmp/innovatech-cs3-tunnel.log" >&2
exit 1
