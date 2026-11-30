#!/usr/bin/env bash
# Switches the Keycloak client "verify" (password + TOTP direct grant, test scripts only) on or off.
#   scripts/verify-client.sh on|off|status
# The client stays off outside test sessions, so nobody has a scriptable login to the portal
# (security report §8). scripts/verify.d/30-accounts.sh switches it on for the account matrix
# and off again when done. kcadm runs inside a Keycloak pod with the pod's own admin password, so
# the password never leaves the cluster.
set -euo pipefail
cd "$(dirname "$0")/.."
export KUBECONFIG=${KUBECONFIG:-$HOME/.kube/innovatech-cs3}

case "${1:-}" in
  on) enabled=true ;;
  off) enabled=false ;;
  status) enabled= ;;
  *) echo "usage: $0 on|off|status" >&2; exit 2 ;;
esac

kubectl -n identity exec deploy/keycloak -c keycloak -- bash -c '
  set -euo pipefail
  trap "rm -f /tmp/kcadm.config" EXIT
  kc() { /opt/keycloak/bin/kcadm.sh "$@" --config /tmp/kcadm.config; }
  kc config credentials --server http://localhost:8080/auth --realm master \
    --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null 2>&1
  id=$(kc get clients -r innovatech -q clientId=verify --fields id --format csv --noquotes)
  [ -n "$1" ] && kc update "clients/$id" -r innovatech -s "enabled=$1"
  echo "verify client enabled: $(kc get "clients/$id" -r innovatech --fields enabled --format csv --noquotes)"' _ "$enabled"
