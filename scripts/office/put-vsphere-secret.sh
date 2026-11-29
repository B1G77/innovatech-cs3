#!/usr/bin/env bash
# Puts the vCenter login from ~/.config/claude-secrets/vsphere.env into Secrets Manager
# (innovatech-cs3/vsphere, created by terraform/office) for mgmt01. The values travel over a pipe:
# never on a command line, in a file in the repo, or in the Terraform state.
set -euo pipefail
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
# shellcheck disable=SC1090
source ~/.config/claude-secrets/vsphere.env
python3 -c 'import json,os; print(json.dumps({k: os.environ[k] for k in ("GOVC_URL", "GOVC_USERNAME", "GOVC_PASSWORD")}))' |
  aws secretsmanager put-secret-value --secret-id innovatech-cs3/vsphere --secret-string file:///dev/stdin >/dev/null
echo "innovatech-cs3/vsphere updated"
