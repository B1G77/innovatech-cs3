# Account matrix (Architecture Design §5.4, FR-14). Sourced by scripts/verify.sh, which provides
# check(). Each invented test account signs in through the public URL with password + TOTP
# (Keycloak client "verify", direct grant) and calls the portal API. A call counts as ALLOWED when
# it passes the rights check and BLOCKED when the portal answers 401 or 403. The calls that would
# change data use input that passes the rights check but changes nothing (an empty onboarding
# form, an employee id that does not exist), so the checks never start a real workflow.

accounts_py=$(cat <<'PY'
import hashlib, hmac, json, struct, sys, time, urllib.error, urllib.parse, urllib.request

secret, base = json.load(sys.stdin), sys.argv[1]
token_url = base + "/auth/realms/innovatech/protocol/openid-connect/token"
ACCOUNTS = ["test-hr", "test-developer", "test-finance", "test-it"]


def totp(seed, now):
    # RFC 6238 with Keycloak's defaults (SHA-1, 6 digits, 30 s). Keycloak uses the stored seed's
    # bytes as the key, so no base32 decoding here.
    mac = hmac.new(seed.encode(), struct.pack(">Q", int(now // 30)), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    return "%06d" % ((struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF) % 1000000)


def http(method, url, token=None, body=None, form=None):
    headers, data = {}, None
    if token:
        headers["Authorization"] = "Bearer " + token
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
    elif body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, ValueError):
        return 0, None


def login(account):
    creds = secret["test_accounts"][account]
    for _ in range(2):
        if 30 - time.time() % 30 < 3:  # a code about to expire may arrive too late
            time.sleep(4)
        form = {"grant_type": "password", "client_id": "verify", "scope": "openid",
                "username": account + "@innovatech.test", "totp": totp(creds["totp_seed"], time.time())}
        form["password"] = creds["password"]
        status, body = http("POST", token_url, form=form)
        if status == 200:
            return body["access_token"]
        # A TOTP code works once (otpPolicyCodeReusable false): wait for the next one.
        time.sleep(31 - time.time() % 30)
    return None


def verdict(status, ok=(200,)):
    """ok: the status codes that prove the call passed the rights check and worked. An empty form
    must come back 422 and an unknown id 404; for a read, only 200 counts."""
    if status in (401, 403):
        return "BLOCKED"
    if status in ok:
        return "ALLOWED"
    return "ERROR-%d" % status


tokens = {a: login(a) for a in ACCOUNTS}
own = {}
for a, t in tokens.items():
    status, body = http("GET", base + "/api/me", t) if t else (0, None)
    own[a] = body["employee"]["id"] if status == 200 else 0

admins = {"test-hr", "test-it"}
rows = []  # (target, account, expected, got)
for a in ACCOUNTS:
    t = tokens[a]
    other = own["test-finance"] if a == "test-hr" else own["test-hr"]
    rows.append(("sign in (password + TOTP)", a, "ALLOWED", "ALLOWED" if t else "BLOCKED"))
    if not t:
        continue
    calls = [
        ("GET /api/me (own record)", "ALLOWED", ("GET", "/api/me", None), (200,)),
        ("GET /api/employees (all)", "ALLOWED" if a in admins else "BLOCKED", ("GET", "/api/employees", None), (200,)),
        ("GET another employee", "ALLOWED" if a in admins else "BLOCKED", ("GET", "/api/employees/%d" % other, None), (200,)),
        ("POST onboard (empty form)", "ALLOWED" if a in admins else "BLOCKED", ("POST", "/api/employees", {}), (422,)),
        ("POST offboard (unknown id)", "ALLOWED" if a in admins else "BLOCKED", ("POST", "/api/employees/0/offboard", None), (404,)),
        ("GET /api/audit", "ALLOWED" if a == "test-it" else "BLOCKED", ("GET", "/api/audit", None), (200,)),
    ]
    for target, expected, (method, path, body), ok in calls:
        status, _ = http(method, base + path, t, body=body)
        rows.append((target, a, expected, verdict(status, ok)))
status, _ = http("GET", base + "/api/employees")
rows.append(("GET /api/employees (all)", "no token", "BLOCKED", verdict(status)))

for row in rows:
    print("|".join(row))
PY
)

accounts_url=${PUBLIC_URL:-$(terraform -chdir=terraform/ops output -raw public_url 2>/dev/null || true)}
# The client "verify" is off outside test sessions (security report §8): on for these sign-ins only.
scripts/verify-client.sh on >/dev/null
accounts_out=$(aws secretsmanager get-secret-value --secret-id innovatech-cs3/identity --query SecretString \
  --output text 2>/dev/null | python3 -c "$accounts_py" "$accounts_url" 2>/dev/null || true)
scripts/verify-client.sh off >/dev/null
check "Keycloak client verify is off outside the account checks" \
  bash -c 'scripts/verify-client.sh status | grep -q "enabled: false"'

# Readable matrix: one row per target, one column per account (a "!" marks an unexpected result).
python3 -c '
import sys
rows = [l.split("|") for l in sys.stdin.read().splitlines() if l.count("|") == 3]
cols = ["test-hr", "test-developer", "test-finance", "test-it", "no token"]
targets = list(dict.fromkeys(r[0] for r in rows))
cell = {(r[0], r[1]): r[3] + ("" if r[2] == r[3] else " !") for r in rows}
print("\nAccount matrix (Architecture Design 5.4)")
print("%-28s" % "" + "".join("%-16s" % c for c in cols))
for t in targets:
    print("%-28s" % t + "".join("%-16s" % cell.get((t, c), "-") for c in cols))
print()' <<<"$accounts_out"

check "account matrix: all four test accounts and all targets ran" \
  [ "$(grep -c '|' <<<"$accounts_out")" -ge 29 ]
while IFS='|' read -r target account expected got; do
  [ -n "$target" ] || continue
  check "$account: $target is $expected" [ "$got" = "$expected" ]
done <<<"$accounts_out"
