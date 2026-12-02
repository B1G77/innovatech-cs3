"""Builds and retires employee workstations on Fontys vSphere (runs on mgmt01, as root).

The onboarding workflow in AWS calls it through Systems Manager Run Command (workstation.sh).
`create` clones the Ubuntu Desktop template into ws-<id> on the workstation VLAN, gives it a fixed
address and a local account through VMware Tools (no network path from mgmt01 to the new VM is
needed), registers it with Systems Manager and tags it with the employee's role. State Manager then
applies the baseline and the role's applications (ansible/roles/workstation); fw01 keeps the VM in
quarantine until the workflow has seen that baseline succeed. `destroy` (offboarding) first saves
the employee's home folder, encrypted, on srv01 (archive_files), then retires the VM.

The last line on stdout is JSON for the workflow. Credentials never appear on a command line.
"""

import datetime
import fcntl
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

import boto3

REGION = "eu-central-1"
ROLES = ("hr", "developer", "finance", "it-admin")
# Office roles get Windows 10 (windows_guest.py); Developer keeps Ubuntu for Docker, IT Admin for its
# Linux tools. terraform/office/ssm.tf picks the baseline by the same split (tag Platform).
PLATFORM = {"hr": "windows", "developer": "linux", "finance": "windows", "it-admin": "linux"}
# One desktop per employee, plus the archived ones during their safety net. fw01, mgmt01 and srv01
# sit in the sibling folder Network.
FOLDER = "/Netlab-DC/vm/_Courses/MA-NCA1/I544337/Workstations"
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
    windows = PLATFORM[role] == "windows"
    template = TEMPLATE
    if windows:
        import windows_guest as wg  # needs pyvmomi (the venv on mgmt01)
        template = wg.TEMPLATE
        admin_password = secrets.token_urlsafe(18) + "aA1!"  # only in memory; the baseline disables the account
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
        if windows and not new_vm and not finished(employee_id):
            # The Administrator password of an unfinished Windows clone is gone: start again.
            log(f"[{name}] unfinished Windows set-up; cloning again")
            govc(env, "vm.power", "-off", "-force", vm_path(name), check=False)
            govc(env, "vm.destroy", vm_path(name))
            new_vm = True
        # The cluster has a host this account may not read, and it may not choose the host itself.
        # On that host govc cannot build the file transfer address that guest.run needs (defect
        # D-16), so a clone placed there is deleted and cloned again. Six tries: on 2 Dec vCenter put
        # three clones of ws-39 in a row on that host.
        for attempt in range(6 if new_vm else 0):
            log(f"[{name}] cloning the desktop template")
            govc(env, "vm.clone", "-vm", template, "-folder", FOLDER, "-pool", POOL,
                 "-datastore-cluster", "DataCluster-Students", "-net", NETWORK, "-c", "2", "-m", "4096",
                 f"-on={'false' if windows else 'true'}", name)  # Windows: customise before the first boot
            host = govc(env, "object.collect", "-s", vm_path(name), "runtime.host").stdout.strip()
            if govc(env, "object.collect", "-s", host, "name", check=False).returncode == 0:
                break
            log(f"[{name}] placed on {host}, which this account cannot read; cloning again")
            govc(env, "vm.destroy", vm_path(name))
        else:
            if new_vm:
                raise RuntimeError(f"{name}: six clones landed on hosts this account cannot read")
    if not new_vm:
        done = finished(employee_id)
        if done:  # a retry after a failure in the last step: the template login may be locked already
            log(f"[{name}] set-up already complete")
            return done
        log(f"[{name}] exists, continuing its set-up")
        govc(env, "vm.power", "-on", vm_path(name), check=False)
    elif windows:
        log(f"[{name}] Windows customisation: name, address {ip}, Administrator password")
        wg.customize(env, vm_path(name), name, ip, admin_password)
        govc(env, "vm.power", "-on", vm_path(name))

    password = secrets.token_urlsafe(18) + ("aA1!" if windows else "")  # Windows: meets any complexity rule
    username = "employee" if windows else name  # Windows: an account named after the computer does not resolve

    def activate():
        return ssm.create_activation(
            IamRole=HOST_ROLE, RegistrationLimit=1, DefaultInstanceName=name,
            ExpirationDate=datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=2),
            Tags=[{"Key": "Case", "Value": "cs3"}])

    # The employee's login only exists inside this script and in Secrets Manager.
    if windows:
        genv = wg.login_env(env, "Administrator", admin_password)
        wait("Windows set-up and VMware Tools", lambda: wg.ready(genv, vm_path(name)), timeout=1800, every=30)
        wg.ensure_name(env, genv, vm_path(name), name, wait)
        activation = activate()
        log(f"[{name}] first settings, local account and Systems Manager agent")
        wg.run_ps(genv, vm_path(name), wg.first_settings(username, password, employee_id, role, activation, REGION),
                  f"set-up inside {name}")
    else:
        wait("VMware Tools", lambda: govc(env, "guest.run", "-l", GUEST_LOGIN, "-vm", vm_path(name), "/bin/true",
                                          check=False).returncode == 0, timeout=900)
        activation = activate()
        log(f"[{name}] first settings, local account and Systems Manager agent")
        linux_first_settings(env, name, ip, username, password, employee_id, role, activation)
    finish = register(name, employee_id, role, activation, username, password, ip)
    if not windows:
        # The template login stays usable for VMware Tools only until here; the baseline also locks it.
        # The lock runs 30 s later: govc deletes its temporary files with this login after the script ends.
        guest_run(env, name, "set -e\nsystemd-run --on-active=30 --unit=innovatech-lock-student usermod -L student\n")
    return finish


def linux_first_settings(env, name, ip, username, password, employee_id, role, activation):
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


def register(name, employee_id, role, activation, username, password, ip):
    def registered():
        info = ssm.describe_instance_information(
            Filters=[{"Key": "ActivationIds", "Values": [activation["ActivationId"]]}])["InstanceInformationList"]
        return info[0]["InstanceId"] if info else None

    mi = wait("Systems Manager registration", registered, timeout=600)
    ssm.delete_activation(ActivationId=activation["ActivationId"])

    # The tags pick the State Manager association: baseline + the applications of this role.
    ssm.add_tags_to_resource(ResourceType="ManagedInstance", ResourceId=mi, Tags=[
        {"Key": "Name", "Value": name}, {"Key": "Role", "Value": "workstation"},
        {"Key": "AppRole", "Value": role}, {"Key": "Platform", "Value": PLATFORM[role]},
        {"Key": "EmployeeId", "Value": str(employee_id)},
        {"Key": "Site", "Value": "office"}, {"Key": "Case", "Value": "cs3"}])
    ssm.put_parameter(Name=f"/innovatech/onprem/{name}-id", Value=mi, Type="String", Overwrite=True)

    secret = json.dumps({"username": username, "password": password, "ip": ip})
    try:
        sm.create_secret(Name=f"innovatech-cs3/workstation/{name}", SecretString=secret,
                         Tags=[{"Key": "Case", "Value": "cs3"}])
    except sm.exceptions.ResourceExistsException:
        sm.put_secret_value(SecretId=f"innovatech-cs3/workstation/{name}", SecretString=secret)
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


ARCHIVE_SETTINGS = "/etc/innovatech/archive.json"  # written by ansible/roles/mgmt
ARCHIVE_EXCLUDES = (".cache", ".local/share/Trash", "thinclient_drives", ".gvfs")  # rebuildable, deleted, or a session mount


def archive_files(env, employee_id):
    """Offboarding: pack the employee's home folder, encrypt it and hand it to srv01.

    tar runs inside the VM as the employee's own account (VMware Tools, no network path needed). The
    plain archive streams from the VM straight into age, so mgmt01 only ever stores the encrypted file;
    the private half of the archive key never reaches mgmt01. srv01 accepts it through a write-only
    rsync account and keeps it read-only for 90 days. Returns the archive name and its SHA-256.
    An unreadable file fails the step (tar exit 2): no incomplete archive, no destroy.
    """
    name = f"ws-{employee_id}"
    try:
        login = json.loads(sm.get_secret_value(SecretId=f"innovatech-cs3/workstation/{name}")["SecretString"])
    except sm.exceptions.ResourceNotFoundException:
        return {"archive": None, "reason": "no workstation login: the set-up never finished"}
    cfg = json.load(open(ARCHIVE_SETTINGS))
    user = login["username"]
    genv = {**env, "GOVC_GUEST_LOGIN": f"{user}:{login['password']}"}  # never on a command line

    state = govc(env, "object.collect", "-s", vm_path(name), "runtime.powerState", check=False).stdout.strip()
    if state != "poweredOn":
        govc(env, "vm.power", "-on", vm_path(name))
    windows = govc(env, "object.collect", "-s", vm_path(name), "config.guestId").stdout.strip().startswith("windows")
    if windows:
        import windows_guest as wg
        wait("VMware Tools", lambda: wg.ready(genv, vm_path(name)), timeout=600)
    else:
        wait("VMware Tools", lambda: govc(genv, "guest.run", "-vm", vm_path(name), "/bin/true",
                                          check=False).returncode == 0, timeout=600)

    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = f"{name}-{stamp}.tar.gz.age"
    excludes = " ".join(f"--exclude='{user}/{e}'" for e in ARCHIVE_EXCLUDES)
    gdir = None
    work = tempfile.mkdtemp(prefix="innovatech-archive-")  # root, 0700; holds only encrypted data
    try:
        # A new directory of the employee's own, created by VMware Tools; only it is cleaned up.
        gdir = govc(genv, "guest.mktemp", "-d", "-vm", vm_path(name), "-t", "innovatech-archive").stdout.strip()
        if windows:  # the work folders of the profile, same archive layout (windows_guest.pack_files)
            wg.run_ps(genv, vm_path(name), wg.pack_files(gdir, user), f"packing the files of {name}")
        else:
            # tar exits 1 when a file changed while it was read (a session may still be open): accepted.
            script = (f"umask 077\ntar --create --gzip --file {gdir}/files.tar.gz --directory /home --one-file-system "
                      f"--warning=no-file-changed {excludes} {user}\nrc=$?\n[ $rc -le 1 ] || exit $rc\n")
            with open(f"{work}/pack.sh", "w") as f:
                f.write(script)
            govc(genv, "guest.upload", "-f", "-vm", vm_path(name), f"{work}/pack.sh", f"{gdir}/pack.sh")
            res = govc(genv, "guest.run", "-vm", vm_path(name), "/bin/sh", f"{gdir}/pack.sh", check=False)
            if res.returncode != 0:
                raise RuntimeError(f"packing the files of {name} failed: {res.stderr.strip()[-300:]}")

        sep = "\\" if windows else "/"
        dl = subprocess.Popen(["govc", "guest.download", "-vm", vm_path(name), f"{gdir}{sep}files.tar.gz", "-"],
                              env=genv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        enc = subprocess.run(["age", "-r", cfg["recipient"], "-o", f"{work}/{archive}"], stdin=dl.stdout,
                             capture_output=True)
        dl.stdout.close()
        dl_err = dl.stderr.read().decode(errors="replace")
        if dl.wait() != 0 or enc.returncode != 0:
            raise RuntimeError(f"download or encryption of {name} failed: {(dl_err or enc.stderr.decode())[-300:]}")
        digest = hashlib.sha256()
        with open(f"{work}/{archive}", "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                digest.update(chunk)
        sha256 = digest.hexdigest()
        size = os.path.getsize(f"{work}/{archive}")

        key = sm.get_secret_value(SecretId="innovatech-cs3/archive-upload-key")["SecretString"]
        fd = os.open(f"{work}/upload.key", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(key if key.endswith("\n") else key + "\n")
        with open(f"{work}/known_hosts", "w") as f:
            f.write(f"{cfg['server']} {cfg['hostkey']}\n")
        ssh = (f"ssh -i {work}/upload.key -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes "
               f"-o UserKnownHostsFile={work}/known_hosts -o ConnectTimeout=20")
        for attempt in (1, 2, 3):
            try:
                up = subprocess.run(["rsync", "-e", ssh, f"{work}/{archive}", f"archive@{cfg['server']}:"],
                                    capture_output=True, text=True, timeout=600)
                if up.returncode == 0:
                    break
                why = up.stderr.strip()[-200:]
            except subprocess.TimeoutExpired:
                why = "no answer within 600 s"
            log(f"[{name}] upload attempt {attempt} failed: {why}")
            if attempt == 3:
                raise RuntimeError(f"upload of {archive} to srv01 failed")
            time.sleep(20)
    finally:
        shutil.rmtree(work, ignore_errors=True)
        if gdir:
            if windows:
                govc(genv, "guest.rmdir", "-r", "-vm", vm_path(name), gdir, check=False)
            else:
                govc(genv, "guest.run", "-vm", vm_path(name), "/bin/rm", "-rf", gdir, check=False)
    log(f"[{name}] work files archived on srv01 as {archive} ({size} bytes)")
    return {"archive": archive, "sha256": sha256, "bytes": size}


def destroy(employee_id):
    """Offboarding: archive the work files on srv01, then snapshot, power off and archive the VM; remove
    its login and managed node. The powered-off VM is a safety net that `purge` removes after a few days.
    No archive, no destroy: if the files cannot be saved, the step fails and the VM stays as it is."""
    name = f"ws-{employee_id}"
    env = govc_env()
    stamp = datetime.date.today().strftime("%Y%m%d")
    archived = f"{name}-archived-{stamp}"
    files = {"archive": None, "reason": "no workstation"}
    if govc(env, "vm.info", vm_path(name)).stdout.strip():
        files = archive_files(env, employee_id)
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
    return {"vm": name, "archived_as": archived, "managed_instance_id": mi, "files": files}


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
