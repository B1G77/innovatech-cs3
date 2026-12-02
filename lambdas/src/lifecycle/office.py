"""Office steps over Systems Manager: the workstation on mgmt01 and the quarantine on fw01.

The Lambda never sleeps. It sends a command and returns its id; Step Functions waits and calls
"poll" again until the command ends. That keeps the long wait (5-15 minutes for a new VM) out of
Lambda's run time and visible in the execution graph.

Events:
  {"action": "workstation_create", "employee_id": 42, "role": "hr"}  -> {"command_id", "instance_id"}
  {"action": "workstation_destroy", "employee_id": 42}                -> {"command_id", "instance_id"}
  {"action": "quarantine_release", "ip": "10.10.10.21"}               -> {"command_id", "instance_id"}
  {"action": "quarantine_block", "employee_id": 42}                   -> same, or {"skipped": true}
  {"action": "poll", "command_id": ..., "instance_id": ...}           -> {"done": bool, "result": {...} or {}}
  {"action": "baseline", "managed_instance_id": "mi-...", "role": "hr", "attempt": 0, "max_attempts": 45}
                                                                      -> {"done": bool, "attempt": n}
"""
import ipaddress
import json
import os
import re

import boto3

from . import common

RUNNING = ("Pending", "InProgress", "Delayed")
OFFICE_NET = ipaddress.ip_network("10.10.10.0/24")
MI_ID = re.compile(r"^mi-[0-9a-f]{17}$")


def _instance(param):
    return boto3.client("ssm").get_parameter(Name=param)["Parameter"]["Value"]


def _send(param, command, timeout):
    """Runs one shell command on an office VM. Arguments are validated before they get here."""
    instance_id = _instance(param)
    resp = boto3.client("ssm").send_command(
        InstanceIds=[instance_id],
        DocumentName="AWS-RunShellScript",
        Parameters={"commands": [command], "executionTimeout": [str(timeout)]},
        TimeoutSeconds=600,  # time to start delivering the command, not to run it
        Comment="innovatech-cs3 lifecycle",
    )
    return {"command_id": resp["Command"]["CommandId"], "instance_id": instance_id}


def _ip(value):
    ip = ipaddress.ip_address(value)
    if ip not in OFFICE_NET:
        raise common.WorkflowError("workstation address outside the office network")
    return str(ip)


def workstation_ip(employee_id):
    """The address of ws-<id>, from the secret that workstation.sh writes; None if there is none."""
    sm = boto3.client("secretsmanager")
    try:
        value = sm.get_secret_value(SecretId=f"innovatech-cs3/workstation/ws-{employee_id}")
    except sm.exceptions.ResourceNotFoundException:
        return None
    return _ip(json.loads(value["SecretString"])["ip"])


def poll(command_id, instance_id):
    ssm = boto3.client("ssm")
    try:
        inv = ssm.get_command_invocation(CommandId=command_id, InstanceId=instance_id)
    except ssm.exceptions.InvocationDoesNotExist:
        return {"done": False, "result": {}}  # SSM needs a few seconds before the invocation exists
    status = inv["Status"]
    if status in RUNNING:
        return {"done": False, "result": {}}
    if status != "Success":
        # Only the status goes into the error: command output can contain names or addresses.
        raise common.WorkflowError(f"office command {status}")
    lines = [line for line in inv.get("StandardOutputContent", "").splitlines() if line.strip()]
    result = {}
    if lines and lines[-1].lstrip().startswith("{"):
        result = json.loads(lines[-1])
    return {"done": True, "result": result}


def baseline(managed_instance_id, role, attempt, max_attempts):
    """Done when the role's own baseline association (terraform/office/ssm.tf) is among the
    workstation's associations and every association reports Success. Any other successful
    association alone does not release the VM from quarantine."""
    if not MI_ID.match(managed_instance_id or ""):
        raise common.WorkflowError("no valid managed instance id from workstation.sh")
    if role not in common.ROLES:
        raise common.WorkflowError("no valid role for the baseline check")
    if attempt >= max_attempts:
        raise common.WorkflowError(f"baseline not applied after {attempt} checks")
    ssm = boto3.client("ssm")
    infos, token = [], None
    try:
        while True:  # every page: a failure or the role's association can be on a later one
            page = ssm.describe_instance_associations_status(
                InstanceId=managed_instance_id, **({"NextToken": token} if token else {}))
            infos += page["InstanceAssociationStatusInfos"]
            token = page.get("NextToken")
            if not token:
                break
    except ssm.exceptions.InvalidInstanceId:
        infos = []  # the VM has not registered with SSM yet
    # Ubuntu desktops run the Ansible baseline, Windows desktops the PowerShell one (ssm.tf).
    required = {f"innovatech-cs3-ansible-ws-{role}", f"innovatech-cs3-windows-ws-{role}"}
    done = (any(i.get("AssociationName") in required for i in infos)
            and all(i["Status"] == "Success" for i in infos))
    return {"done": done, "attempt": attempt + 1, "associations": len(infos)}


def handler(event, _context=None):
    action = event["action"]
    mgmt = os.environ.get("MGMT01_PARAM", "/innovatech/onprem/mgmt01-id")
    fw = os.environ.get("FW01_PARAM", "/innovatech/onprem/fw01-id")
    if action == "workstation_create":
        role = event["role"]
        if role not in common.ROLES:
            raise common.WorkflowError(f"unknown role {role}")
        return _send(mgmt, f"sudo /opt/innovatech/workstation.sh create {int(event['employee_id'])} {role}", 3600)
    if action == "workstation_destroy":
        return _send(mgmt, f"sudo /opt/innovatech/workstation.sh destroy {int(event['employee_id'])}", 3600)
    if action == "quarantine_release":
        return _send(fw, f"sudo /opt/innovatech/quarantine.sh release {_ip(event['ip'])}", 300)
    if action == "quarantine_block":
        ip = workstation_ip(int(event["employee_id"]))
        if ip is None:
            return {"skipped": True}  # no workstation was ever built (failed or dry-run onboarding)
        return {"skipped": False, **_send(fw, f"sudo /opt/innovatech/quarantine.sh block {ip}", 300)}
    if action == "poll":
        return poll(event["command_id"], event["instance_id"])
    if action == "baseline":
        return baseline(event.get("managed_instance_id"), event.get("role"), int(event.get("attempt", 0)), int(event.get("max_attempts", 45)))
    raise common.WorkflowError(f"unknown action {action}")
