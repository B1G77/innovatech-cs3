#!/usr/bin/env bash
# Checks a deployed session and prints PASS or FAIL per check. Exit code = number of FAILs.
# Run it after scripts/deploy.sh.
set -uo pipefail
cd "$(dirname "$0")/.."
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
export KUBECONFIG=${KUBECONFIG:-$HOME/.kube/innovatech-cs3}
fails=0
check() {  # check "<what>" <command...>: PASS when the command succeeds
  local what=$1; shift
  if "$@" >/dev/null 2>&1; then echo "PASS  $what"; else echo "FAIL  $what"; fails=$((fails + 1)); fi
}

# Micro-segmentation (P3-06): the same database probe from two namespaces. Only hr-portal has a
# policy that opens port 5432 to the data subnets. The probe waits 10 s: kube-router installs a new
# pod's rules about a second after it starts (Architecture Design §11). Prints ALLOWED, BLOCKED or ERROR.
db=$(terraform -chdir=terraform/data output -raw db_endpoint)
probe() {
  local overrides out
  overrides=$(python3 -c 'import json,sys; print(json.dumps({"spec": {
    "automountServiceAccountToken": False,
    "securityContext": {"runAsNonRoot": True, "runAsUser": 999, "seccompProfile": {"type": "RuntimeDefault"}},
    "containers": [{"name": "probe", "image": "postgres:18.6", "command": ["sh", "-c", "sleep 10; pg_isready -h \"$0\" -p 5432 -t 5", sys.argv[1]],
      "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True, "capabilities": {"drop": ["ALL"]}}}]}}))' "$db")
  out=$(kubectl -n "$1" run "probe-$RANDOM" --rm -i --quiet --restart=Never --image=postgres:18.6 \
    --labels=db-access=true --overrides="$overrides" 2>&1)
  case "$out" in  # only pg_isready's own answer counts; any other failure is an ERROR
    *"accepting connections"*) echo ALLOWED ;;
    *"no response"*) echo BLOCKED ;;
    *) echo ERROR ;;
  esac
}

check "3 nodes Ready" bash -c '[ "$(kubectl get nodes --no-headers | grep -c " Ready ")" = 3 ]'
check "agents in two zones" bash -c '[ "$(kubectl get nodes -l "!node-role.kubernetes.io/control-plane" -o jsonpath="{.items[*].metadata.labels.topology\.kubernetes\.io/zone}" | tr " " "\n" | sort -u | wc -l | tr -d " ")" = 2 ]'
check "server runs no workloads (taint)" bash -c 'kubectl get node -l node-role.kubernetes.io/control-plane -o jsonpath="{.items[0].spec.taints}" | grep -q CriticalAddonsOnly'
check "schema job completed" bash -c 'kubectl -n hr-portal get job db-migrate -o jsonpath="{.status.succeeded}" | grep -q 1'
check "default-deny in every namespace except the kube-* ones" bash -c 'for ns in $(kubectl get ns -o name | cut -d/ -f2 | grep -v -E "^kube-"); do kubectl -n "$ns" get networkpolicy default-deny >/dev/null || exit 1; done'
check "hr-portal reaches the database" [ "$(probe hr-portal)" = ALLOWED ]
check "hr-test cannot reach the database" [ "$(probe hr-test)" = BLOCKED ]
check "RDS master login not left in the cluster (D-12)" bash -c '[ -z "$(kubectl get secrets -A --no-headers 2>/dev/null | grep -E " (db-master|db-credentials) ")" ]'
check "portal signs in to the database as hr_app" bash -c '[ "$(kubectl -n hr-portal get configmap portal-config -o jsonpath="{.data.PGUSER}")" = hr_app ]'
check "RDS: gp2, encrypted, private, deletion protection" bash -c '[ "$(aws rds describe-db-instances --db-instance-identifier innovatech-cs3 --query "DBInstances[0].[StorageType,StorageEncrypted,PubliclyAccessible,DeletionProtection]" --output text)" = "$(printf "gp2\tTrue\tFalse\tTrue")" ]'
check "no node has a public IP" bash -c '[ -z "$(aws ec2 describe-instances --filters Name=tag:Case,Values=cs3 Name=instance-state-name,Values=running --query "Reservations[].Instances[].PublicIpAddress" --output text)" ]'
check "no password value in the code (tracked and untracked files)" bash -c '[ -n "$(git ls-files --cached --others --exclude-standard -- terraform k8s db scripts)" ] && ! git grep --untracked -n -i -E "password *[:=] *[^ ]" -- terraform k8s db scripts | grep -v -E "manage_master_user_password|PGPASSWORD=\{|PGPASSWORD=\\\$|_PASSWORD=\"\\\$"'
check "destroy.sh never destroys the network or data roots" bash -c '! grep -q -E "terraform/(network|data)" scripts/destroy.sh'

# The checks of each component (scripts/verify.d/NN-<part>.sh), which use check() above.
for part in scripts/verify.d/*.sh; do
  [ -e "$part" ] || continue
  # shellcheck disable=SC1090
  . "$part"
done

exit $fails
