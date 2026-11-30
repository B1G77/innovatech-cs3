"""Builds and retires employee workstations on Fontys vSphere (runs on mgmt01, as root).

The onboarding workflow in AWS calls it through Systems Manager Run Command (workstation.sh).
`create` clones the Ubuntu Desktop template into ws-<id> on the workstation VLAN, gives it a fixed
address and a local account through VMware Tools (no network path from mgmt01 to the new VM is
needed), registers it with Systems Manager and tags it with the employee's role. State Manager then
applies the baseline and the role's applications (ansible/roles/workstation); fw01 keeps the VM in
quarantine until the workflow has seen that baseline succeed.

The last line on stdout is JSON for the workflow. Credentials never appear on a command line.
"""

import datetime
import fcntl
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time

import boto3

REGION = "eu-central-1"
ROLES = ("hr", "developer", "finance", "it-admin")
FOLDER = "/Netlab-DC/vm/_Courses/MA-NCA1/I544337"
POOL = "/Netlab-DC/host/Netlab-Cluster-B/Resources/_Courses-RP-B/MA-NCA1-RP/I544337"
TEMPLATE = "/Netlab-DC/vm/_Templates/All Courses/Templ_Ubuntu-Linux_Desktop_24.04.3"
NETWORK = "1196_I544337_PVlanA"
GUEST_LOGIN = "student:student"  # the template's default login; locked at the end of the set-up
HOST_ROLE = "innovatech-onprem-host-role"

ssm = boto3.client("ssm", region_name=REGION)
sm = boto3.client("secretsmanager", region_name=REGION)


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def govc_env():
    login = json.loads(sm.get_secret_value(SecretId="innovatech-cs3/vsphere")["SecretString"])
    return {**os.environ, **login}


def govc(env, *args, check=True):
    return subprocess.run(["govc", *args], env=env, capture_output=True, text=True, check=check)


def vm_path(name):
    return f"{FOLDER}/{name}"


def address(employee_id):
    # 10.10.10.100-249: one fixed address per employee id, outside the range of ws01/ws02.
    return f"10.10.10.{100 + employee_id % 150}"


def guest_run(env, name, script):
    """Runs a shell script as root inside the VM through VMware Tools (upload, run, delete)."""
    # VMware Tools hands the command line to /bin/sh unquoted, so "sh -c '...'" breaks (found in
    # Case Study 2). Both the script and a small runner are uploaded as files instead.
    runner = ("#!/bin/sh\necho student | sudo -S -p '' bash /tmp/innovatech-setup.sh\nrc=$?\n"
              "rm -f /tmp/innovatech-setup.sh /tmp/innovatech-run.sh\nexit $rc\n")
    for content, target in ((script, "/tmp/innovatech-setup.sh"), (runner, "/tmp/innovatech-run.sh")):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write(content)
            local = f.name
        try:
            govc(env, "guest.upload", "-f", "-l", GUEST_LOGIN, "-vm", vm_path(name), local, target)
        finally:
            os.unlink(local)
    res = govc(env, "guest.run", "-l", GUEST_LOGIN, "-vm", vm_path(name), "/bin/sh", "/tmp/innovatech-run.sh", check=False)
    if res.returncode != 0:
        raise RuntimeError(f"set-up inside {name} failed: {res.stderr.strip()[-500:]}")


def wait(what, test, timeout, every=15):
    end = time.time() + timeout
    while time.time() < end:
        result = test()
        if result:
            return result
        time.sleep(every)
    raise TimeoutError(f"timed out waiting for {what}")


def address_in_use(env, employee_id):
    """Another active workstation (not archived) whose id maps to the same address, if any."""
    for path in govc(env, "ls", FOLDER).stdout.split():
        m = re.search(r"/ws-(\d+)$", path)
        if m and int(m.group(1)) != employee_id and address(int(m.group(1))) == address(employee_id):
            return path.rsplit("/", 1)[1]
    return None


def create(employee_id, role):
    name, ip = f"ws-{employee_id}", address(employee_id)
    env = govc_env()
    # The address follows from the id (150 addresses); two active VMs must never share one, because
    # the desktop connection and the firewall clearance both go by address.
    # One lock for the check and the clone: two workflows can run workstation.sh at the same time
    # (the SSM agent runs several commands in parallel), and both could pass the check before
    # either clone shows up in the folder. vm.clone returns once the VM exists.
    with open("/run/lock/innovatech-workstation.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        clash = address_in_use(env, employee_id)
        if clash:
            raise RuntimeError(f"{ip} is in use by {clash}; offboard it or extend the address range")
        new_vm = govc(env, "vm.info", vm_path(name), check=True).stdout.strip() == ""
        # The cluster has a host this account may not read, and it may not choose the host itself.
        # On that host govc cannot build the file transfer address that guest.run needs (defect
        # D-16), so a clone placed there is deleted and cloned again.
        for attempt in range(3 if new_vm else 0):
            log(f"[{name}] cloning the desktop template")
            govc(env, "vm.clone", "-vm", TEMPLATE, "-folder", FOLDER, "-pool", POOL,
                 "-datastore-cluster", "DataCluster-Students", "-net", NETWORK, "-c", "2", "-m", "4096",
                 "-on=true", name)
            host = govc(env, "object.collect", "-s", vm_path(name), "runtime.host").stdout.strip()
            if govc(env, "object.collect", "-s", host, "name", check=False).returncode == 0:
                break
            log(f"[{name}] placed on {host}, which this account cannot read; cloning again")
            govc(env, "vm.destroy", vm_path(name))
        else:
            if new_vm:
                raise RuntimeError(f"{name}: three clones landed on hosts this account cannot read")
    if not new_vm:
        done = finished(employee_id)
        if done:  # a retry after a failure in the last step: the template login may be locked already
            log(f"[{name}] set-up already complete")
            return done
        log(f"[{name}] exists, continuing its set-up")
        govc(env, "vm.power", "-on", vm_path(name), check=False)

    wait("VMware Tools", lambda: govc(env, "guest.run", "-l", GUEST_LOGIN, "-vm", vm_path(name), "/bin/true",
                                      check=False).returncode == 0, timeout=900)

    password = secrets.token_urlsafe(18)
    username = name
    activation = ssm.create_activation(
        IamRole=HOST_ROLE, RegistrationLimit=1, DefaultInstanceName=name,
        ExpirationDate=datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=2),
        Tags=[{"Key": "Case", "Value": "cs3"}])

    # The employee's login only exists inside this script and in Secrets Manager.
    log(f"[{name}] first settings, local account and Systems Manager agent")
    guest_run(env, name, f"""set -e
hostnamectl set-hostname {name}
grep -q " {name}$" /etc/hosts || echo "127.0.1.1 {name}" >> /etc/hosts
nic=$(ip -o link | awk -F': ' '$2 ~ /^en/ {{print $2; exit}}')
rm -f /etc/netplan/*.yaml
cat > /etc/netplan/60-office.yaml <<NETPLAN
network:
  version: 2
  ethernets:
    $nic:
      addresses: [{ip}/24]
      routes: [{{to: default, via: 10.10.10.1}}]
      nameservers: {{addresses: [10.10.0.10]}}
NETPLAN
chmod 600 /etc/netplan/60-office.yaml
netplan apply
id {username} >/dev/null 2>&1 || useradd -m -s /bin/bash -c "Innovatech employee {employee_id}" {username}
echo '{username}:{password}' | chpasswd
install -d -m 755 /etc/innovatech
echo '{json.dumps({"username": username, "employee_id": employee_id, "role": role})}' > /etc/innovatech/employee.json
for i in $(seq 1 30); do snap list amazon-ssm-agent >/dev/null 2>&1 && break; snap install amazon-ssm-agent --classic && break; sleep 20; done
snap stop amazon-ssm-agent
/snap/amazon-ssm-agent/current/amazon-ssm-agent -register -y -code '{activation["ActivationCode"]}' -id '{activation["ActivationId"]}' -region {REGION} >/dev/null
snap start amazon-ssm-agent
""")

    def registered():
        info = ssm.describe_instance_information(
            Filters=[{"Key": "ActivationIds", "Values": [activation["ActivationId"]]}])["InstanceInformationList"]
        return info[0]["InstanceId"] if info else None

    mi = wait("Systems Manager registration", registered, timeout=600)
    ssm.delete_activation(ActivationId=activation["ActivationId"])

    # The tags pick the State Manager association: baseline + the applications of this role.
    ssm.add_tags_to_resource(ResourceType="ManagedInstance", ResourceId=mi, Tags=[
        {"Key": "Name", "Value": name}, {"Key": "Role", "Value": "workstation"},
        {"Key": "AppRole", "Value": role}, {"Key": "EmployeeId", "Value": str(employee_id)},
        {"Key": "Site", "Value": "office"}, {"Key": "Case", "Value": "cs3"}])
    ssm.put_parameter(Name=f"/innovatech/onprem/{name}-id", Value=mi, Type="String", Overwrite=True)

    secret = json.dumps({"username": username, "password": password, "ip": ip})
    try:
        sm.create_secret(Name=f"innovatech-cs3/workstation/{name}", SecretString=secret,
                         Tags=[{"Key": "Case", "Value": "cs3"}])
    except sm.exceptions.ResourceExistsException:
        sm.put_secret_value(SecretId=f"innovatech-cs3/workstation/{name}", SecretString=secret)

    # The template login stays usable for VMware Tools only until here; the baseline also locks it.
    # The lock runs 30 s later: govc deletes its temporary files with this login after the script ends.
    guest_run(env, name, "set -e\nsystemd-run --on-active=30 --unit=innovatech-lock-student usermod -L student\n")
    return {"vm": name, "ip": ip, "managed_instance_id": mi}


def finished(employee_id):
    """The result of a completed set-up of ws-<id> (managed node online, login secret stored), or None.
    mgmt01 may not read the login secret, only check that it exists."""
    name = f"ws-{employee_id}"
    try:
        mi = ssm.get_parameter(Name=f"/innovatech/onprem/{name}-id")["Parameter"]["Value"]
        sm.describe_secret(SecretId=f"innovatech-cs3/workstation/{name}")
    except (ssm.exceptions.ParameterNotFound, sm.exceptions.ResourceNotFoundException):
        return None
    info = ssm.describe_instance_information(Filters=[{"Key": "InstanceIds", "Values": [mi]}])["InstanceInformationList"]
    online = info and info[0]["PingStatus"] == "Online"
    return {"vm": name, "ip": address(employee_id), "managed_instance_id": mi} if online else None


def destroy(employee_id):
    """Offboarding: snapshot, power off and archive the VM; remove its login and managed node.
    The archived disk is kept for the retention period and removed by `purge`."""
    name = f"ws-{employee_id}"
    env = govc_env()
    stamp = datetime.date.today().strftime("%Y%m%d")
    archived = f"{name}-archived-{stamp}"
    if govc(env, "vm.info", vm_path(name)).stdout.strip():
        govc(env, "snapshot.create", "-vm", vm_path(name), f"offboarded-{stamp}")
        govc(env, "vm.power", "-off", "-force", vm_path(name), check=False)
        # Only a VM that is really off may lose its active name: the rename frees its address.
        state = govc(env, "object.collect", "-s", vm_path(name), "runtime.powerState", check=False).stdout.strip()
        if state != "poweredOff":
            raise RuntimeError(f"{name} is still {state or 'in an unknown power state'}; its address stays reserved")
        with open("/run/lock/innovatech-workstation.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # renaming frees the address (see create)
            govc(env, "vm.change", "-vm", vm_path(name), "-name", archived)
    try:
        mi = ssm.get_parameter(Name=f"/innovatech/onprem/{name}-id")["Parameter"]["Value"]
        ssm.deregister_managed_instance(InstanceId=mi)
        ssm.delete_parameter(Name=f"/innovatech/onprem/{name}-id")
    except (ssm.exceptions.ParameterNotFound, ssm.exceptions.InvalidInstanceId):
        mi = None
    try:
        sm.delete_secret(SecretId=f"innovatech-cs3/workstation/{name}", ForceDeleteWithoutRecovery=True)
    except sm.exceptions.ResourceNotFoundException:
        pass
    return {"vm": name, "archived_as": archived, "managed_instance_id": mi}


def purge(days):
    env = govc_env()
    cutoff = datetime.date.today() - datetime.timedelta(days=days)
    removed = []
    for path in govc(env, "ls", FOLDER).stdout.split():
        m = re.search(r"/ws-\d+-archived-(\d{8})$", path)
        if m and datetime.datetime.strptime(m.group(1), "%Y%m%d").date() < cutoff:
            govc(env, "vm.destroy", path)
            removed.append(path.rsplit("/", 1)[1])
    return {"purged": removed}


def main(argv):
    if len(argv) == 3 and argv[0] == "create" and argv[1].isdigit() and argv[2] in ROLES:
        result = create(int(argv[1]), argv[2])
    elif len(argv) == 2 and argv[0] == "destroy" and argv[1].isdigit():
        result = destroy(int(argv[1]))
    elif len(argv) == 2 and argv[0] == "purge" and argv[1].isdigit():
        result = purge(int(argv[1]))
    else:
        print("usage: workstation.sh create <employee_id> <hr|developer|finance|it-admin> | destroy <employee_id> | purge <days>",
              file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
