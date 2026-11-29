#!/usr/bin/env bash
# Lifecycle part of a session start (Clara): Kubernetes RBAC for people, then the schedules on.
# The Lambdas and state machines live in the persistent root terraform/lifecycle (applied once);
# between sessions their schedules are off, because the database and the NAT gateway are down.
set -euo pipefail
cd "$(dirname "$0")/../.."
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
export KUBECONFIG=${KUBECONFIG:-$HOME/.kube/innovatech-cs3}

kubectl apply -f k8s/rbac/rbac.yaml

aws lambda get-function --function-name innovatech-cs3-lifecycle-poller >/dev/null 2>&1 ||
  { echo "terraform/lifecycle is not applied: no poller Lambda" >&2; exit 1; }
for rule in innovatech-cs3-lifecycle-poller innovatech-cs3-lifecycle-anonymise; do
  aws events enable-rule --name "$rule"
done
# The daily anonymise run may fall outside a session, so every session start runs it once too.
aws lambda invoke --function-name innovatech-cs3-lifecycle-anonymise --invocation-type Event /dev/null >/dev/null
echo "Lifecycle: RBAC applied, poller (1 min) and anonymise (daily) schedules enabled."
