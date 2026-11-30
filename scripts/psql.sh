#!/usr/bin/env bash
# Runs one SQL statement against the hr database from a throwaway pod in hr-portal, as the RDS
# master (Secret db-master, created for this run and deleted after it). Only invented test data,
# never real people.
# psql starts after 3 s: "kubectl run -i" attaches late and loses the output of a pod that ends sooner.
#   scripts/psql.sh "SELECT id, name, status FROM employees;"
set -euo pipefail
export KUBECONFIG=${KUBECONFIG:-$HOME/.kube/innovatech-cs3}
[ $# -eq 1 ] || { echo "usage: $0 \"<sql>\"" >&2; exit 2; }

overrides=$(python3 -c 'import json,sys; print(json.dumps({"spec": {
  "automountServiceAccountToken": False,
  "securityContext": {"runAsNonRoot": True, "runAsUser": 999, "seccompProfile": {"type": "RuntimeDefault"}},
  "containers": [{"name": "psql", "image": "postgres:18.6", "command": ["sh", "-c", "sleep 3; psql -v ON_ERROR_STOP=1 -c \"$0\"", sys.argv[1]],
    "envFrom": [{"secretRef": {"name": "db-master"}}],
    "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True, "capabilities": {"drop": ["ALL"]}}}]}}))' "$1")
"$(dirname "$0")/db-master.sh" create
trap '"$(dirname "$0")/db-master.sh" delete' EXIT
kubectl -n hr-portal run "psql-$RANDOM" --rm -i --quiet --restart=Never --image=postgres:18.6 \
  --labels=db-access=true --overrides="$overrides"
