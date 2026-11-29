#!/usr/bin/env bash
# Edge part of a session end: points the persistent CloudFront distribution back at origin.invalid
# (terraform/ops default, RFC 6761), so between sessions it never names a deleted load balancer.
# Same guard as scripts/deploy.sh: applied only when the plan changes nothing but the distribution.
# terraform/ops needs TF_VAR_alert_email in the environment, as for the deploy.
set -euo pipefail
cd "$(dirname "$0")/../.."
[ -d terraform/ops/.terraform/providers ] || terraform -chdir=terraform/ops init -input=false >/dev/null
plan=$(mktemp)
trap 'rm -f "$plan" "$plan.tfplan"' EXIT
terraform -chdir=terraform/ops plan -input=false -no-color -out="$plan.tfplan" | tee "$plan" | grep -E '^Plan:|No changes' || true
if grep -q 'No changes' "$plan"; then
  echo "CloudFront origin already origin.invalid."
elif grep -q '^Plan: 0 to add, 1 to change, 0 to destroy' "$plan" && grep -q 'aws_cloudfront_distribution' "$plan"; then
  terraform -chdir=terraform/ops apply -input=false "$plan.tfplan"
else
  echo "terraform/ops wants more than the CloudFront origin change: review it by hand" >&2; exit 1
fi
