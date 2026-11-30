#!/usr/bin/env bash
# Creates the two keys of the work-file archive and puts their private halves into Secrets Manager
# (the empty secrets come from terraform/office/iam.tf). Prints the public halves for
# ansible/group_vars/all/archive.yml. The private halves exist only in a temporary folder, which
# is deleted on exit, and travel to Secrets Manager over a pipe.
#   scripts/office/put-archive-keys.sh           first set-up; refuses if a key is already set
#   scripts/office/put-archive-keys.sh --rotate  new keys; archives made before stay readable only
#                                                with the old decryption key (keep a copy first)
set -euo pipefail
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
UPLOAD=innovatech-cs3/archive-upload-key DECRYPT=innovatech-cs3/archive-decrypt-key

if [ "${1:-}" != "--rotate" ]; then
  for id in $UPLOAD $DECRYPT; do
    # Any AWS error (expired login, missing secret) stops the script here: set -e.
    versions=$(aws secretsmanager list-secret-version-ids --secret-id "$id" --query 'length(Versions)' --output text)
    if [ "$versions" != "0" ]; then
      echo "$id already has a value; use --rotate to replace it" >&2
      exit 1
    fi
  done
fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
umask 077
ssh-keygen -q -t ed25519 -N "" -C "mgmt01-archive-upload" -f "$tmp/upload"
age-keygen -o "$tmp/age.key" 2>/dev/null

aws secretsmanager put-secret-value --secret-id $UPLOAD --secret-string "file://$tmp/upload" >/dev/null
aws secretsmanager put-secret-value --secret-id $DECRYPT --secret-string "file://$tmp/age.key" >/dev/null

echo "Secrets set. Public halves for ansible/group_vars/all/archive.yml:"
echo "archive_upload_pubkey: $(cut -d' ' -f1,2 "$tmp/upload.pub")"
echo "archive_age_recipient: $(age-keygen -y "$tmp/age.key")"
