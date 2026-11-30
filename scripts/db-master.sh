#!/usr/bin/env bash
# Puts the RDS master login into the short-lived Secret hr-portal/db-master, or deletes it.
#   scripts/db-master.sh create   read the current value from Secrets Manager (RDS rotates it every 7 days)
#   scripts/db-master.sh delete
# Only the schema Job (deploy.sh), the role Job (deploy.d/20-identity.sh) and scripts/psql.sh use it,
# and each deletes it again when done. The portal and the Lambdas sign in as hr_app (defect D-12).
set -euo pipefail
cd "$(dirname "$0")/.."
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
export KUBECONFIG=${KUBECONFIG:-$HOME/.kube/innovatech-cs3}

case "${1:-}" in
  create)
    endpoint=$(terraform -chdir=terraform/data output -raw db_endpoint)
    dbname=$(terraform -chdir=terraform/data output -raw db_name)
    secret=$(terraform -chdir=terraform/data output -raw db_secret_arn)
    # Piped from Secrets Manager into the Secret, never written to disk.
    aws secretsmanager get-secret-value --secret-id "$secret" --query SecretString --output text |
      python3 -c 'import json,sys; s=json.load(sys.stdin); h,d=sys.argv[1:]; print(f"PGHOST={h}\nPGPORT=5432\nPGDATABASE={d}\nPGUSER={s["username"]}\nPGPASSWORD={s["password"]}\nPGSSLMODE=require")' "$endpoint" "$dbname" |
      kubectl -n hr-portal create secret generic db-master --from-env-file=/dev/stdin --dry-run=client -o yaml |
      kubectl apply -f - >/dev/null ;;
  delete)
    kubectl -n hr-portal delete secret db-master --ignore-not-found >/dev/null ;;
  *)
    echo "usage: $0 create|delete" >&2; exit 2 ;;
esac
