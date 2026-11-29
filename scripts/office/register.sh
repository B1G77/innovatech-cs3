#!/usr/bin/env bash
# Registers an office VM on Fontys vSphere with AWS Systems Manager as a hybrid managed node (mi-...),
# replacing any old registration, and tags it. State Manager then applies the baseline by its Role
# tag, and the lifecycle workflow reaches it through Run Command. Taken over from Case Study 2.
#
#   scripts/office/register.sh <vm> <role> <address>      role: firewall | server | mgmt | workstation
#
# Runs from the Mac (SSH to fw01 on the netlab WAN; LAN hosts through fw01). The activation code is
# created here, travels to the VM over SSH stdin and is never on a command line or in a file.
set -euo pipefail
export AWS_PROFILE=${AWS_PROFILE:-Goncalo} AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-eu-central-1} AWS_PAGER=""
FW=192.168.121.10

name=$1 role=$2 addr=$3
case $role in
  firewall) iam_role=innovatech-onprem-firewall-role ;;
  mgmt) iam_role=innovatech-onprem-mgmt-role ;;
  server | workstation) iam_role=innovatech-onprem-host-role ;;
  *) echo "role must be firewall, server, mgmt or workstation" >&2; exit 2 ;;
esac
jump=(); [ "$addr" = "$FW" ] || jump=(-J "student@$FW")
ssh=(ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new "${jump[@]}" "student@$addr")

# Old managed nodes with this name (dead registrations from an earlier case) go first.
for old in $(aws ssm describe-instance-information --filters Key=tag:Name,Values="$name" \
    --query 'InstanceInformationList[].InstanceId' --output text); do
  aws ssm deregister-managed-instance --instance-id "$old" && echo "[$name] old $old deregistered"
done

# One activation per VM, valid for one registration and one day.
read -r aid code < <(aws ssm create-activation --iam-role "$iam_role" --registration-limit 1 \
  --default-instance-name "$name" --expiration-date "$(date -u -v+1d +%Y-%m-%dT%H:%M:%SZ)" \
  --tags Key=Case,Value=cs3 --query '[ActivationId,ActivationCode]' --output text)

echo "$aid $code" | "${ssh[@]}" 'read -r aid code; set -e
  snap list amazon-ssm-agent >/dev/null 2>&1 || sudo snap install amazon-ssm-agent --classic
  sudo snap stop amazon-ssm-agent
  sudo /snap/amazon-ssm-agent/current/amazon-ssm-agent -register -y -code "$code" -id "$aid" -region '"$AWS_DEFAULT_REGION"' >/dev/null
  sudo snap start amazon-ssm-agent'

id=$("${ssh[@]}" "sudo cat /var/lib/amazon/ssm/registration" |
  python3 -c "import json,sys; print(json.load(sys.stdin)['ManagedInstanceID'])")
aws ssm add-tags-to-resource --resource-type ManagedInstance --resource-id "$id" \
  --tags Key=Name,Value="$name" Key=Role,Value="$role" Key=Site,Value=office Key=Case,Value=cs3
# The workflow finds fw01 and mgmt01 by these parameters (contracts: /innovatech/onprem/<vm>-id).
aws ssm put-parameter --name "/innovatech/onprem/$name-id" --type String --value "$id" --overwrite >/dev/null
echo "[$name] $id registered, Role=$role"
