# Lifecycle checks (Clara). Sourced by scripts/verify.sh, which provides check "<what>" <command...>.

lifecycle_rule_enabled() {
  [ "$(aws events describe-rule --name "innovatech-cs3-lifecycle-$1" --query State --output text)" = ENABLED ]
}

# The poller ran at least once in the last 10 minutes and none of those runs raised an error.
lifecycle_poller_healthy() {
  local start end inv err
  start=$(python3 -c 'import datetime as d; print((d.datetime.now(d.UTC) - d.timedelta(minutes=10)).isoformat())')
  end=$(python3 -c 'import datetime as d; print(d.datetime.now(d.UTC).isoformat())')
  metric() {
    aws cloudwatch get-metric-statistics --namespace AWS/Lambda --metric-name "$1" --statistics Sum \
      --dimensions Name=FunctionName,Value=innovatech-cs3-lifecycle-poller --period 600 \
      --start-time "$start" --end-time "$end" --query 'sum(Datapoints[].Sum)' --output text
  }
  inv=$(metric Invocations); err=$(metric Errors)
  python3 -c 'import sys; i, e = (float(x) if x not in ("None", "") else 0 for x in sys.argv[1:]); sys.exit(0 if i > 0 and e == 0 else 1)' "$inv" "$err"
}

lifecycle_can() {  # lifecycle_can <yes|no> <group> <verb> <resource> [namespace]
  [ "$(kubectl auth can-i "$3" "$4" ${5:+-n "$5"} --as=verify-user --as-group="innovatech:$2")" = "$1" ]
}

check "state machines innovatech-cs3-onboard and -offboard exist" bash -c 'a=$(aws sts get-caller-identity --query Account --output text); for f in onboard offboard; do aws stepfunctions describe-state-machine --state-machine-arn "arn:aws:states:eu-central-1:$a:stateMachine:innovatech-cs3-$f" >/dev/null || exit 1; done'
check "lifecycle poller schedule enabled" lifecycle_rule_enabled poller
check "GDPR anonymise schedule enabled" lifecycle_rule_enabled anonymise
check "lifecycle poller ran in the last 10 minutes without errors" lifecycle_poller_healthy
check "RBAC: it-admin may do everything" lifecycle_can yes it-admin '*' '*'
check "RBAC: developer reads pods in hr-portal" lifecycle_can yes developer get pods hr-portal
check "RBAC: developer cannot read secrets in hr-portal" lifecycle_can no developer get secrets hr-portal
check "RBAC: developer cannot change deployments in hr-portal" lifecycle_can no developer update deployments hr-portal
check "RBAC: auditor lists nodes but reads no secrets" bash -c '[ "$(kubectl auth can-i list nodes --as=v --as-group=innovatech:auditor)" = yes ] && [ "$(kubectl auth can-i get secrets -A --as=v --as-group=innovatech:auditor)" = no ]'
