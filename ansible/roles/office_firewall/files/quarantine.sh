#!/bin/bash
# Device-posture gate on fw01 (Architecture Design 6.2). The onboarding workflow runs it through
# Systems Manager Run Command once a workstation's baseline has succeeded; offboarding blocks it.
#
#   quarantine.sh release <ip>   the workstation leaves quarantine (full office rules apply)
#   quarantine.sh block <ip>     back into quarantine; open connections are cut
#   quarantine.sh list           cleared workstations
set -euo pipefail
STATE=/etc/innovatech/cleared.nft
action=${1:-} ip=${2:-}

valid_ip() { [[ $1 =~ ^10\.10\.10\.([0-9]{1,3})$ ]] && (( BASH_REMATCH[1] >= 2 && BASH_REMATCH[1] <= 254 )); }

save() {  # rewrite the file nftables.conf includes, from the live set
  local elems
  elems=$(nft -j list set inet filter cleared | python3 -c 'import json,sys
d=json.load(sys.stdin)["nftables"]
s=[x["set"] for x in d if "set" in x][0]
print(", ".join(e if isinstance(e,str) else e["prefix"]["addr"] for e in s.get("elem",[])))')
  { echo "# Written by quarantine.sh: workstations that passed their baseline."
    [ -n "$elems" ] && echo "add element inet filter cleared { $elems }"; } > "$STATE.tmp"
  mv "$STATE.tmp" "$STATE"
}

case $action in
  release)
    valid_ip "$ip" || { echo "not a workstation address: $ip" >&2; exit 2; }
    nft add element inet filter cleared "{ $ip }"
    save; logger -t innovatech-posture "released $ip"; echo "released $ip" ;;
  block)
    valid_ip "$ip" || { echo "not a workstation address: $ip" >&2; exit 2; }
    nft delete element inet filter cleared "{ $ip }" 2>/dev/null || true
    conntrack -D -s "$ip" >/dev/null 2>&1 || true
    conntrack -D -d "$ip" >/dev/null 2>&1 || true
    save; logger -t innovatech-posture "blocked $ip"; echo "blocked $ip" ;;
  list) nft list set inet filter cleared ;;
  *) echo "usage: quarantine.sh release|block <ip> | list" >&2; exit 2 ;;
esac
