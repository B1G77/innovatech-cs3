#!/usr/bin/env bash
# Ends a working session: destroys the platform root (cluster + NAT gateway) and stops the database.
# The network and the data are kept: this script never destroys those two roots.
# Fails when a CS3 instance or NAT gateway is still running afterwards, so nothing burns money overnight.
set -euo pipefail
cd "$(dirname "$0")/.."
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
DB=innovatech-cs3

# What must happen before the cluster goes (scripts/destroy.d), e.g. pause the lifecycle poller.
for part in scripts/destroy.d/*.sh; do
  [ -e "$part" ] || continue
  bash "$part" || echo "WARNING: $part failed; continuing" >&2
done

pkill -f "AWS-StartPortForwardingSession.*6443" || true  # the API tunnel opened by scripts/kubeconfig.sh
# Init only when needed: a registry outage must not stop a session from ending.
[ -d terraform/platform/.terraform/providers ] || terraform -chdir=terraform/platform init -input=false >/dev/null
terraform -chdir=terraform/platform destroy

# A stopped database costs only its storage. AWS starts it again by itself after 7 days.
case $(aws rds describe-db-instances --db-instance-identifier $DB --query 'DBInstances[0].DBInstanceStatus' --output text) in
  stopped | stopping) ;;
  *) aws rds wait db-instance-available --db-instance-identifier $DB
     aws rds stop-db-instance --db-instance-identifier $DB >/dev/null ;;
esac

left=$(aws ec2 describe-instances --filters Name=tag:Case,Values=cs3 Name=instance-state-name,Values=pending,running,stopping \
  --query 'Reservations[].Instances[].InstanceId' --output text)
nat=$(aws ec2 describe-nat-gateways --filter Name=tag:Case,Values=cs3 Name=state,Values=pending,available \
  --query 'NatGateways[].NatGatewayId' --output text)
if [ -n "$left$nat" ]; then
  echo "STILL RUNNING: instances [$left] NAT gateways [$nat]" >&2
  exit 1
fi
echo "Nothing left running (instances, NAT gateways); database stopping. Network and data kept."
