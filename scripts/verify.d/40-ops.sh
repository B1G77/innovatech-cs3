# Operations checks (Dara): edge, logs, masking, monitoring, cost. Sourced by scripts/verify.sh,
# which provides check "<what>" <command...>. Names start with ops_ so nothing in verify.sh is
# overwritten.

ops_url=$(terraform -chdir=terraform/ops output -raw public_url 2>/dev/null)
ops_alb=$(terraform -chdir=terraform/platform output -raw alb_dns 2>/dev/null)
ops_status() { curl -s -o /dev/null -w '%{http_code}' --max-time 15 "$1"; } # HTTP status, 000 if no answer

# ---------------- edge: CloudFront -> ALB -> Traefik ----------------
check "portal answers through CloudFront (/healthz = 200)" [ "$(ops_status "$ops_url/healthz")" = 200 ]
check "HTTP is redirected to HTTPS" bash -c "curl -s -o /dev/null -w '%{redirect_url}' --max-time 15 '${ops_url/https:/http:}/' | grep -q '^https://'"
check "Keycloak admin console blocked at the edge (/auth/admin = 403)" [ "$(ops_status "$ops_url/auth/admin/")" = 403 ]
check "master realm blocked at the edge (/auth/realms/master = 403)" [ "$(ops_status "$ops_url/auth/realms/master/")" = 403 ]
check "metrics blocked at the edge (/metrics = 403)" [ "$(ops_status "$ops_url/metrics")" = 403 ]
# The ALB's security group admits CloudFront only, so a direct request gets no answer at all.
check "ALB unreachable without CloudFront" [ "$(curl -s -o /dev/null -w '%{http_code}' --max-time 8 "http://$ops_alb/")" = 000 ]

# ---------------- logs (FR-17, NFR-17) ----------------
ops_recent() {  # ops_recent <group>: at least one event in the last 10 minutes
  [ "$(aws logs filter-log-events --log-group-name "$1" --start-time $(( ($(date +%s) - 600) * 1000 )) \
      --max-items 1 --query 'length(events)' --output text 2>/dev/null | head -1)" -ge 1 ] 2>/dev/null
}
check "container logs reach CloudWatch (last 10 min)" ops_recent /innovatech-cs3/containers
check "node journal reaches CloudWatch (last 10 min)" ops_recent /innovatech-cs3/nodes
check "k3s audit log reaches CloudWatch (last 10 min)" ops_recent /innovatech-cs3/k3s-audit
check "every cs3 log group has a retention period" bash -c '[ "$(aws logs describe-log-groups --log-group-name-prefix /innovatech-cs3/ --query "length(logGroups[?retentionInDays==null])" --output text)" = 0 ]'
check "Fluent Bit runs on all 3 nodes" bash -c '[ "$(kubectl -n observability get ds fluent-bit -o jsonpath="{.status.numberReady}")" = 3 ]'

# Masking (NFR-06), end to end: a pod logs an invented address; CloudWatch must hold the masked
# form and never the original.
ops_mask_probe() {
  local tag="mask-probe-$RANDOM$RANDOM" start=$(( ($(date +%s) - 60) * 1000 )) found=""
  kubectl -n observability run "$tag" --restart=Never --image=busybox:1.37 --labels=app.kubernetes.io/name=mask-probe \
    --overrides='{"spec":{"automountServiceAccountToken":false,"securityContext":{"runAsNonRoot":true,"runAsUser":65534,"seccompProfile":{"type":"RuntimeDefault"}},"containers":[{"name":"p","image":"busybox:1.37","command":["sh","-c","echo \"$0 login by test-hr@innovatech.test\"; sleep 5","'"$tag"'"],"securityContext":{"allowPrivilegeEscalation":false,"readOnlyRootFilesystem":true,"capabilities":{"drop":["ALL"]}}}]}}' >/dev/null || return 1
  for _ in $(seq 1 12); do  # Fluent Bit flushes every 5 s; CloudWatch indexes within a minute
    sleep 10
    found=$(aws logs filter-log-events --log-group-name /innovatech-cs3/containers --start-time "$start" \
      --filter-pattern "\"$tag\"" --query 'events[].message' --output text 2>/dev/null)
    [ -n "$found" ] && break
  done
  kubectl -n observability delete pod "$tag" --ignore-not-found --wait=false >/dev/null
  case "$found" in
    *"test-hr@innovatech.test"*) return 1 ;;  # leaked
    *"***@innovatech.test"*) return 0 ;;
    *) return 1 ;;                            # never arrived
  esac
}
check "e-mail address masked before CloudWatch (probe pod)" ops_mask_probe
# And a sample of what is already there: the last hour of every cluster group, no plain address.
ops_no_plain_email() {
  local group
  for group in containers nodes k3s-audit; do
    aws logs filter-log-events --log-group-name "/innovatech-cs3/$group" --start-time $(( ($(date +%s) - 3600) * 1000 )) \
      --max-items 2000 --query 'events[].message' --output text 2>/dev/null
  done | python3 -c 'import re,sys; sys.exit(1 if re.search(r"[A-Za-z0-9._+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}", sys.stdin.read()) else 0)'
}
check "no plain e-mail address in a 1-hour log sample" ops_no_plain_email

# ---------------- monitoring (FR-18) ----------------
check "Grafana answers through CloudFront" [ "$(ops_status "$ops_url/grafana/api/health")" = 200 ]
check "Grafana login goes to Keycloak" bash -c "curl -sL -o /dev/null -w '%{url_effective}' --max-time 20 '$ops_url/grafana/login' | grep -q '/auth/realms/innovatech/'"
ops_targets() {  # ops_targets <filter>: every active Prometheus target matching the filter is up
  # Through a port-forward: the Prometheus image has no wget or curl, and default-deny blocks the
  # API server's service proxy.
  local pf rc
  kubectl -n observability port-forward svc/kps-prometheus 19090:9090 >/dev/null 2>&1 & pf=$!
  for _ in $(seq 1 20); do curl -s -m 2 localhost:19090/-/ready >/dev/null && break; sleep 0.5; done
  curl -s -m 10 'http://localhost:19090/api/v1/targets?state=active' |
    python3 -c 'import json,sys; t=[x for x in json.load(sys.stdin)["data"]["activeTargets"] if sys.argv[1] in x["labels"].get("job","")]; sys.exit(0 if t and all(x["health"]=="up" for x in t) else 1)' "$1"
  rc=$?
  kill "$pf" 2>/dev/null
  return $rc
}
check "Prometheus: every active target up" ops_targets ""
check "Prometheus: portal target up" ops_targets portal
check "portal alert rules loaded" kubectl -n observability get prometheusrule innovatech
ops_host_network_pods() {  # names of observability pods on the host network, other than the two node agents
  kubectl -n observability get pods -o json | python3 -c 'import json,sys
allowed = {"fluent-bit", "prometheus-node-exporter"}
pods = json.load(sys.stdin)["items"]
sys.exit(any(p["spec"].get("hostNetwork") and p["metadata"]["labels"].get("app.kubernetes.io/name") not in allowed for p in pods))'
}
check "only Fluent Bit and node-exporter use the host network in observability" ops_host_network_pods

# ---------------- cost and alerts (FR-19, NFR-15) ----------------
check "budget innovatech-cs3-monthly exists with 4 notifications" bash -c '[ "$(aws budgets describe-notifications-for-budget --account-id "$(aws sts get-caller-identity --query Account --output text)" --budget-name innovatech-cs3-monthly --query "length(Notifications)" --output text)" = 4 ]'
check "alert topic has a confirmed e-mail subscription" bash -c 'aws sns list-subscriptions-by-topic --topic-arn "$(terraform -chdir=terraform/ops output -raw alerts_topic_arn)" --query "Subscriptions[?Protocol==\`email\`].SubscriptionArn" --output text | grep -q "^arn:"'
