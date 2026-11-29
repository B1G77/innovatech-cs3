#!/usr/bin/env bash
# Lifecycle part of a session end (Clara): schedules off before the cluster and the NAT gateway go,
# so the poller does not fail every minute against a stopped database.
set -euo pipefail
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""

for rule in innovatech-cs3-lifecycle-poller innovatech-cs3-lifecycle-anonymise; do
  aws events disable-rule --name "$rule" 2>/dev/null || echo "rule $rule not found (terraform/lifecycle not applied?)"
done

# A workflow that is still running fails once Keycloak or the database is gone; say so now.
account=$(aws sts get-caller-identity --query Account --output text)
for flow in onboard offboard; do
  running=$(aws stepfunctions list-executions --status-filter RUNNING \
    --state-machine-arn "arn:aws:states:eu-central-1:$account:stateMachine:innovatech-cs3-$flow" \
    --query 'length(executions)' --output text 2>/dev/null || echo 0)
  [ "$running" = 0 ] || echo "WARNING: $running $flow execution(s) still running; they will end as failed." >&2
done
echo "Lifecycle schedules disabled."
