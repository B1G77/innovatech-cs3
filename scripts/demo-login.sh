#!/usr/bin/env bash
# Sign-in helper for the live demo. Invented test accounts only (@innovatech.test).
#   scripts/demo-login.sh                list the accounts and the sites
#   scripts/demo-login.sh <account>      show the user name, copy the secret to the clipboard, show the TOTP code
#   scripts/demo-login.sh temp <id>      copy the temporary first-login secret of employee <id> (what IT hands over)
#   scripts/demo-login.sh code           ask for a TOTP key (base32, hidden input) and show its current code
# <account>: test-hr, test-developer, test-finance, test-it (from Secrets Manager innovatech-cs3/identity)
#            or an onboarded employee from ~/.config/claude-secrets/innovatech-cs3-demo-logins.json
#            (emma: HR, james: developer, olivia: finance, liam: IT admin; logins set at their first login).
# Secrets never appear on screen: they go to the clipboard (pbcopy). A TOTP code works once, so the
# script waits for a fresh 30-second window when fewer than 8 seconds are left.
set -euo pipefail
cd "$(dirname "$0")/.."
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
LOCAL="$HOME/.config/claude-secrets/innovatech-cs3-demo-logins.json"

demo_py=$(cat <<'PY'
import base64, getpass, hashlib, hmac, json, os, struct, subprocess, sys, time

mode, arg, local, url = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
TEST = ["test-hr", "test-developer", "test-finance", "test-it"]


def code(key, now):
    mac = hmac.new(key, struct.pack(">Q", int(now // 30)), hashlib.sha1).digest()
    o = mac[-1] & 0x0F
    return "%06d" % ((struct.unpack(">I", mac[o:o + 4])[0] & 0x7FFFFFFF) % 1000000)


def show_code(key):
    left = 30 - time.time() % 30
    if left < 8:
        print("Waiting %d s for a fresh code..." % left, flush=True)
        time.sleep(left + 0.5)
        left = 30 - time.time() % 30
    print("TOTP code   %s   (valid %d s more)" % (code(key, time.time()), left))


def clip(text):
    subprocess.run(["pbcopy"], input=text.encode(), check=True)


def b32(text):
    k = text.replace(" ", "").upper()
    return base64.b32decode(k + "=" * (-len(k) % 8))


def accounts():
    ident = json.loads(sys.stdin.read() or "{}")
    acc = {a: {"username": a + "@innovatech.test", "secret": v["password"], "key": v["totp_seed"].encode(),
               "note": "test account"} for a, v in ident.get("test_accounts", {}).items()}
    if os.path.exists(local):
        for k, v in json.load(open(local)).items():
            acc[k] = {"username": v["username"], "secret": v["secret"], "key": b32(v["totp_b32"]),
                      "note": "employee %d, own desktop ws-%d" % (v["id"], v["id"])}
    return acc


if mode == "list":
    acc = accounts()
    print("Sites (sign in once; the same browser window then opens the others without a new login)")
    for name, path in [("HR portal (production)", "/"), ("HR portal (acceptance)", "/test/"),
                       ("Remote desktop (Guacamole)", "/desktop/"), ("Grafana (IT role only)", "/grafana/")]:
        print("  %-28s %s%s" % (name, url, path))
    print("\nAccounts (scripts/demo-login.sh <account>)")
    for k, v in acc.items():
        print("  %-15s %-32s %s" % (k, v["username"], v["note"]))
elif mode == "account":
    acc = accounts()
    if arg not in acc:
        sys.exit("unknown account %r; run scripts/demo-login.sh for the list" % arg)
    a = acc[arg]
    clip(a["secret"])
    print("User name   %s" % a["username"])
    print("Secret      copied to the clipboard (paste it into the field)")
    show_code(a["key"])
elif mode == "temp":
    clip(json.loads(sys.stdin.read())["password"])
    print("Temporary first-login secret of employee %s copied to the clipboard." % arg)
    print("Keycloak asks for a new one and for TOTP enrolment (scan the QR code with an authenticator app).")
elif mode == "code":
    show_code(b32(getpass.getpass("TOTP key (base32, input hidden): ")))
PY
)

url=$(terraform -chdir=terraform/ops output -raw public_url 2>/dev/null || echo "https://d3opkld0ql7lp7.cloudfront.net")
identity() { aws secretsmanager get-secret-value --secret-id innovatech-cs3/identity --query SecretString --output text; }

case "${1:-}" in
  "") identity | python3 -c "$demo_py" list - "$LOCAL" "$url" ;;
  temp)
    [ -n "${2:-}" ] || { echo "usage: $0 temp <employee id>" >&2; exit 2; }
    aws secretsmanager get-secret-value --secret-id "innovatech-cs3/initial-password/$2" --query SecretString \
      --output text | python3 -c "$demo_py" temp "$2" "$LOCAL" "$url" ;;
  code) python3 -c "$demo_py" code - "$LOCAL" "$url" </dev/tty ;;
  -h|--help) sed -n '2,12p' "$0" ;;
  *) identity | python3 -c "$demo_py" account "$1" "$LOCAL" "$url" ;;
esac
