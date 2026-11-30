#!/usr/bin/env bash
# Starts a working session: database on, cluster up (platform root), namespaces and network
# policies, database secret, schema. Check the result with scripts/verify.sh.
# The persistent roots (terraform/network, terraform/data) are applied by hand, once.
# Terraform shows its plan and waits for "yes": read it before you answer.
set -euo pipefail
cd "$(dirname "$0")/.."
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
export KUBECONFIG="$HOME/.kube/innovatech-cs3"
DB=innovatech-cs3

aws sts get-caller-identity >/dev/null || { echo "Not logged in: aws sso login --profile $AWS_PROFILE" >&2; exit 1; }

# destroy.sh stops the database between sessions; it starts while the cluster is being built.
db_status() { aws rds describe-db-instances --db-instance-identifier $DB --query 'DBInstances[0].DBInstanceStatus' --output text; }
while [ "$(db_status)" = stopping ]; do sleep 15; done  # a stop must finish before a start
[ "$(db_status)" = stopped ] && aws rds start-db-instance --db-instance-identifier $DB >/dev/null

# Init only when needed: a registry outage must not stop a session from starting.
[ -d terraform/platform/.terraform/providers ] || terraform -chdir=terraform/platform init -input=false >/dev/null
terraform -chdir=terraform/platform apply

echo "Waiting for the k3s API and three Ready nodes (k3s installs at first boot, a few minutes)..."
for _ in $(seq 1 40); do scripts/kubeconfig.sh >/dev/null 2>&1 && break; sleep 15; done
for _ in $(seq 1 30); do [ "$(kubectl get nodes --no-headers 2>/dev/null | grep -c ' Ready ')" = 3 ] && break; sleep 10; done
[ "$(kubectl get nodes --no-headers 2>/dev/null | grep -c ' Ready ')" = 3 ] ||
  { echo "No 3 Ready nodes: see /var/log/cloud-init-output.log on the nodes (Session Manager)" >&2; exit 1; }
kubectl get nodes -L topology.kubernetes.io/zone

# The k3s ingress (Traefik): two replicas over two zones instead of the chart's one.
kubectl apply -f k8s/traefik-config.yaml

# Every namespace except the k3s system ones starts with default-deny + DNS.
kubectl apply -f k8s/namespaces.yaml
for ns in default $(kubectl get -f k8s/namespaces.yaml -o name | cut -d/ -f2); do
  kubectl -n "$ns" apply -f k8s/default-policies.yaml
done

# Database credentials: read from Secrets Manager and piped into a Kubernetes Secret, never written to disk.
aws rds wait db-instance-available --db-instance-identifier $DB
endpoint=$(terraform -chdir=terraform/data output -raw db_endpoint)
dbname=$(terraform -chdir=terraform/data output -raw db_name)
secret=$(terraform -chdir=terraform/data output -raw db_secret_arn)
aws secretsmanager get-secret-value --secret-id "$secret" --query SecretString --output text |
  python3 -c 'import json,sys; s=json.load(sys.stdin); h,d=sys.argv[1:]; print(f"PGHOST={h}\nPGPORT=5432\nPGDATABASE={d}\nPGUSER={s["username"]}\nPGPASSWORD={s["password"]}\nPGSSLMODE=require")' "$endpoint" "$dbname" |
  kubectl -n hr-portal create secret generic db-credentials --from-env-file=/dev/stdin --dry-run=client -o yaml | kubectl apply -f -

# Schema: CREATE ... IF NOT EXISTS, so a redeploy leaves existing data alone.
kubectl -n hr-portal create configmap db-schema --from-file=schema.sql=db/schema.sql --dry-run=client -o yaml | kubectl apply -f -
kubectl -n hr-portal delete job db-migrate --ignore-not-found
kubectl apply -f k8s/db-migrate.yaml
kubectl -n hr-portal wait --for=condition=complete job/db-migrate --timeout=300s
kubectl -n hr-portal logs job/db-migrate
# The CloudFront distribution (persistent, terraform/ops) points at this session's ALB. The update is
# applied only when it changes nothing but the distribution's origin.
if [ -d terraform/ops ] && terraform -chdir=terraform/platform output -raw alb_dns >/dev/null 2>&1; then
  [ -d terraform/ops/.terraform/providers ] || terraform -chdir=terraform/ops init -input=false >/dev/null
  plan=$(mktemp)
  terraform -chdir=terraform/ops plan -input=false -no-color -out="$plan.tfplan" \
    -var "alb_dns=$(terraform -chdir=terraform/platform output -raw alb_dns)" | tee "$plan" | grep -E '^Plan:|No changes' || true
  if grep -q 'No changes' "$plan"; then :
  elif grep -q '^Plan: 0 to add, 1 to change, 0 to destroy' "$plan" && grep -q 'aws_cloudfront_distribution' "$plan"; then
    terraform -chdir=terraform/ops apply -input=false "$plan.tfplan"
  else
    echo "terraform/ops wants more than the CloudFront origin change: review it by hand" >&2; exit 1
  fi
  rm -f "$plan" "$plan.tfplan"
fi

# The parts of each component (scripts/deploy.d/NN-<part>.sh), in order: identity, portal,
# observability, desktop, lifecycle. Each one is idempotent.
for part in scripts/deploy.d/*.sh; do
  [ -e "$part" ] || continue
  echo "== $part"
  bash "$part"
done
echo "Cluster ready. export KUBECONFIG=$KUBECONFIG. Check: scripts/verify.sh. End: scripts/destroy.sh."
