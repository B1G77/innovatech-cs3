# Desktop checks (Dara): Guacamole through CloudFront, its database login, guacd and its fence.
# Sourced by scripts/verify.sh, which provides check "<what>" <command...>.

desk_url=$(terraform -chdir=terraform/ops output -raw public_url 2>/dev/null)

check "Guacamole answers through CloudFront (/desktop/ = 200)" \
  [ "$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 "$desk_url/desktop/")" = 200 ]
check "guacd running" bash -c '[ "$(kubectl -n desktop get deploy guacd -o jsonpath="{.status.readyReplicas}")" = 1 ]'
check "Guacamole web running" bash -c '[ "$(kubectl -n desktop get deploy guacamole -o jsonpath="{.status.readyReplicas}")" = 1 ]'
check "guacamole database initialised (Job complete)" bash -c 'kubectl -n desktop get job guacamole-db-init -o jsonpath="{.status.succeeded}" | grep -q 1'
check "RDS master login not left in namespace desktop" bash -c '! kubectl -n desktop get secret guacamole-db-init >/dev/null 2>&1'
check "guacd may only reach 10.10.10.0/24 on 3389" bash -c '[ "$(kubectl -n desktop get networkpolicy guacd -o jsonpath="{.spec.egress[*].to[*].ipBlock.cidr}:{.spec.egress[*].ports[*].port}")" = "10.10.10.0/24:3389" ]'

# The lifecycle Lambdas' path: the admin login from Secrets Manager gets a REST token, which is then
# revoked. The login travels on stdin (curl --data @-), never on a command line.
desk_api_login() {
  local token
  token=$(aws secretsmanager get-secret-value --secret-id innovatech-cs3/guacamole --query SecretString --output text |
    python3 -c 'import json,sys,urllib.parse as u; s=json.load(sys.stdin); print(u.urlencode({"username": s["username"], "password": s["password"]}))' |
    curl -s --max-time 20 --data @- "$desk_url/desktop/api/tokens" |
    python3 -c 'import json,sys; r=json.load(sys.stdin); print(r["authToken"] if r.get("dataSource")=="postgresql" else "")' 2>/dev/null)
  [ -n "$token" ] || return 1
  curl -s -o /dev/null --max-time 10 -X DELETE -H "Guacamole-Token: $token" "$desk_url/desktop/api/session"
}
check "Guacamole REST login with the Lambdas' admin account" desk_api_login
