#!/usr/bin/env bash
# The work files of offboarded employees, kept encrypted on srv01 for 90 days (Architecture Design §8).
#   scripts/archive-files.sh list                      the archives on srv01, with date and size
#   scripts/archive-files.sh restore <archive> [dir]   fetch one, check its SHA-256, decrypt and unpack
#                                                      it into [dir] (default: ./restored/<archive>)
#   SHA256=<hash> scripts/archive-files.sh restore ...   also compare with the hash from the
#                                                      "Offboarding finished" mail or the audit log
# The archive travels over a Session Manager channel (no SSH, no open port). The decryption key goes
# from Secrets Manager straight into age through a pipe: it never touches the disk. Reading that key
# is an admin permission, and CloudTrail records every read.
set -euo pipefail
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
STORE=/srv/archive/store

srv01=$(aws ssm describe-instance-information --filters Key=tag:Name,Values=srv01 \
  --query 'InstanceInformationList[0].InstanceId' --output text)
[[ "$srv01" =~ ^mi-[0-9a-f]{17}$ ]] || { echo "srv01 is not online in Systems Manager" >&2; exit 1; }

# Runs one command as root on srv01 and prints only what it writes between the two markers. The
# session runs its command without a shell, and the command travels base64-encoded, so pipes and
# quotes in it survive.
on_srv01() {
  local b64
  b64=$(printf 'echo ==BEGIN==; %s; echo; echo ==END==\n' "$1" | base64 | tr -d '\n')
  script -q /dev/null aws ssm start-session --target "$srv01" --document-name AWS-StartNonInteractiveCommand \
    --parameters "command=[\"sudo sh -c 'echo $b64 | base64 -d | sh'\"]" < /dev/null 2>/dev/null |
    tr -d '\r' | sed -n '/^==BEGIN==$/,/^==END==$/p' | sed '1d;$d'
}

case "${1:-}" in
  list)
    on_srv01 "ls -l --time-style=+%Y-%m-%d $STORE | grep -v '\\.sha256$' | tail -n +2" | sed '/^$/d' ;;
  restore)
    name=${2:-}
    [[ "$name" =~ ^ws-[0-9]+-[0-9]{8}T[0-9]{6}Z\.tar\.gz\.age$ ]] || { echo "usage: $0 restore ws-<id>-<time>.tar.gz.age [dir]" >&2; exit 2; }
    out=${3:-restored/${name%.tar.gz.age}}
    tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
    on_srv01 "base64 -w0 $STORE/$name" | tr -d '\n' | base64 -d > "$tmp/$name"
    want=$(on_srv01 "cut -d' ' -f1 $STORE/$name.sha256" | tr -d '\n')
    have=$(shasum -a 256 "$tmp/$name" | cut -d' ' -f1)
    [ -n "$want" ] && [ "$want" = "$have" ] || { echo "SHA-256 mismatch: srv01 recorded '$want', received '$have'" >&2; exit 1; }
    echo "SHA-256 matches the value srv01 recorded at arrival: $have"
    if [ -n "${SHA256:-}" ]; then
      [ "$SHA256" = "$have" ] || { echo "SHA-256 differs from the offboarding record: '$SHA256'" >&2; exit 1; }
      echo "SHA-256 also matches the offboarding record"
    fi
    mkdir -p "$out"
    aws secretsmanager get-secret-value --secret-id innovatech-cs3/archive-decrypt-key --query SecretString --output text |
      age -d -i - "$tmp/$name" | tar -xz -C "$out"
    echo "Restored into $out:"; find "$out" -maxdepth 2 | head -20 ;;
  *) sed -n '2,10p' "$0"; exit 2 ;;
esac
