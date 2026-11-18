#!/usr/bin/env bash
# Probe the sandbox service control policy (SCP) for what CS3 needs (design spec, week 10 step 0).
# Prints a markdown table. Leaves nothing behind: every "create" call uses --dry-run or input that
# cannot succeed (resources that do not exist), so it fails either on the SCP or on validation.
#   DENIED  = the error is an authorisation error.
#   ALLOWED = the call succeeded, or got past authorisation and failed on validation.
# Read the "Response" column yourself: a service may validate before it authorises.
set -u
export AWS_PROFILE="${AWS_PROFILE:-Goncalo}" AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-eu-central-1}" AWS_PAGER=""

ACCOUNT=$(aws sts get-caller-identity --query Account --output text 2>/dev/null) || {
  echo "Not signed in. Run: aws sso login --profile $AWS_PROFILE" >&2
  exit 1
}

probe() {
  local name=$1 out verdict
  shift
  out=$("$@" 2>&1)
  if echo "$out" | grep -qiE 'AccessDenied|UnauthorizedOperation|not authorized|explicit deny'; then
    verdict=DENIED
  else
    verdict=ALLOWED
  fi
  out=$(echo "$out" | tr '\n' ' ' | tr -s ' ' | tr '|' '/' | cut -c1-160)
  echo "| $name | $verdict | ${out:-ok} |"
}

FAKE_ROLE="arn:aws:iam::${ACCOUNT}:role/cs3-probe-does-not-exist"
rds_create() { # extra flags come in as arguments
  aws rds create-db-instance --db-instance-identifier cs3-probe --engine postgres \
    --db-instance-class db.t3.micro --allocated-storage 20 --master-username probe \
    --master-user-password "probe-never-created-1" --db-subnet-group-name cs3-probe-does-not-exist \
    --no-publicly-accessible "$@"
}

echo "Sandbox probe, account ${ACCOUNT}, region ${AWS_DEFAULT_REGION}, $(date -u +%Y-%m-%dT%H:%MZ)"
echo
echo "| Check | Verdict | Response (first 160 characters) |"
echo "|---|---|---|"
probe "EKS list clusters" aws eks list-clusters --query 'clusters' --output text
probe "EKS create cluster" aws eks create-cluster --name cs3-probe --role-arn "$FAKE_ROLE" \
  --resources-vpc-config subnetIds=subnet-00000000000000000,subnet-00000000000000001
probe "EKS create node group" aws eks create-nodegroup --cluster-name cs3-probe-does-not-exist \
  --nodegroup-name probe --subnets subnet-00000000000000000 --node-role "$FAKE_ROLE"
probe "RDS describe instances" aws rds describe-db-instances --query 'DBInstances[].DBInstanceIdentifier' --output text
probe "RDS create, gp2, single AZ" rds_create --storage-type gp2
probe "RDS create, gp3" rds_create --storage-type gp3
probe "RDS create, Multi-AZ" rds_create --storage-type gp2 --multi-az
probe "EBS create gp3 volume" aws ec2 create-volume --dry-run --availability-zone "${AWS_DEFAULT_REGION}a" \
  --size 1 --volume-type gp3
probe "Budgets describe" aws budgets describe-budgets --account-id "$ACCOUNT" --query 'Budgets[].BudgetName' --output text
probe "Budgets create" aws budgets create-budget --account-id "$ACCOUNT" \
  --budget 'BudgetName=cs3-probe,BudgetType=COST,TimeUnit=MONTHLY,BudgetLimit={Amount=-1,Unit=USD}'
aws budgets delete-budget --account-id "$ACCOUNT" --budget-name cs3-probe >/dev/null 2>&1 # in case -1 was accepted
probe "Cost Explorer query" aws ce get-cost-and-usage --granularity DAILY --metrics UnblendedCost \
  --time-period "Start=$(date -u -v-2d +%F),End=$(date -u -v-1d +%F)" --query 'ResultsByTime[0].Total.UnblendedCost.Amount' --output text
probe "ALB create" aws elbv2 create-load-balancer --name cs3-probe --type application --scheme internet-facing \
  --subnets subnet-00000000000000000 subnet-00000000000000001
probe "NAT gateway create" aws ec2 create-nat-gateway --dry-run --subnet-id subnet-00000000000000000 \
  --allocation-id eipalloc-00000000000000000
probe "IAM list roles" aws iam list-roles --max-items 1 --query 'Roles[0].RoleName' --output text
probe "IAM create role" aws iam create-role --role-name cs3-probe --assume-role-policy-document '{"not":"a policy"}'
probe "IAM create instance profile (list)" aws iam list-instance-profiles --max-items 1 --query 'InstanceProfiles[0].InstanceProfileName' --output text
probe "IAM create OIDC provider" aws iam create-open-id-connect-provider --url https://cs3-probe.invalid/not/valid?x
probe "SSM create activation" aws ssm create-activation --iam-role cs3-probe-does-not-exist --registration-limit 1
probe "Secrets Manager list" aws secretsmanager list-secrets --max-results 1 --query 'SecretList[0].Name' --output text
probe "Step Functions list" aws stepfunctions list-state-machines --max-results 1 --query 'stateMachines[0].name' --output text
probe "CloudTrail describe" aws cloudtrail describe-trails --query 'trailList[].Name' --output text
probe "CloudFront list" aws cloudfront list-distributions --max-items 1 --query 'DistributionList.Quantity' --output text
probe "CloudFront create" aws cloudfront create-distribution --distribution-config \
  '{"CallerReference":"cs3-probe","Comment":"cs3-probe","Enabled":false,"Origins":{"Quantity":1,"Items":[{"Id":"probe","DomainName":"cs3-probe.invalid","CustomOriginConfig":{"HTTPPort":80,"HTTPSPort":443,"OriginProtocolPolicy":"http-only"}}]},"DefaultCacheBehavior":{"TargetOriginId":"no-such-origin","ViewerProtocolPolicy":"https-only"}}'
