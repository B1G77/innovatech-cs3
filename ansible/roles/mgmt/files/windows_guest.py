"""Windows desktops for the office roles: the parts of workstation.py that differ from Ubuntu.

vCenter's Sysprep customisation gives a fresh clone of the Windows 10 template its name, its fixed
address and a random Administrator password. VMware Tools then runs PowerShell inside the VM with
that login, as it runs shell scripts with the template login on Ubuntu, so mgmt01 needs no network
path to the new VM. The Administrator password lives only in memory here; the baseline disables
the account once the employee's account exists (terraform/office/files/windows-baseline.ps1).
"""

import json
import os
import subprocess
import tempfile
import time
import urllib.parse

TEMPLATE = "/Netlab-DC/vm/_Templates/All Courses/Templ_Windows10_Edu_22H2_X64"
POWERSHELL = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
TIMEZONE = 110  # W. Europe Standard Time (Microsoft time zone index)
SSM_SETUP = "https://amazon-ssm-{region}.s3.{region}.amazonaws.com/latest/windows_amd64/AmazonSSMAgentSetup.exe"
# Work folders of the employee's profile that offboarding keeps (AppData and the like are rebuildable).
ARCHIVE_FOLDERS = ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos", "Favorites")


def customize(env, path, name, ip, admin_password):
    """Sysprep customisation through the vSphere API. govc builds a Linux customisation for a VM
    whose VMware Tools never ran, so it cannot customise a fresh Windows clone (found 2 Dec)."""
    from pyVim.connect import Disconnect, SmartConnect
    from pyVmomi import vim

    url = env["GOVC_URL"]
    u = urllib.parse.urlparse(url if "://" in url else "https://" + url)
    si = SmartConnect(host=u.hostname, port=u.port or 443, user=env["GOVC_USERNAME"], pwd=env["GOVC_PASSWORD"])
    try:
        vm = si.content.searchIndex.FindByInventoryPath(path.lstrip("/"))
        if vm is None:
            raise RuntimeError(f"{path} not found for customisation")
        c = vim.vm.customization
        spec = c.Specification(
            identity=c.Sysprep(
                guiUnattended=c.GuiUnattended(autoLogon=False, autoLogonCount=0, timeZone=TIMEZONE,
                                              password=c.Password(value=admin_password, plainText=True)),
                userData=c.UserData(computerName=c.FixedName(name=name), fullName="Innovatech IT",
                                    orgName="Innovatech", productId=""),
                identification=c.Identification(joinWorkgroup="WORKGROUP"),
                # Windows 10 ships the built-in Administrator disabled, and VMware Tools cannot log in
                # to a disabled account. The template signs in once by itself after Sysprep, which runs
                # this command. (An automatic Administrator sign-in broke the template's Sysprep, 2 Dec.)
                guiRunOnce=c.GuiRunOnce(commandList=["cmd.exe /c net user Administrator /active:yes"])),
            globalIPSettings=c.GlobalIPSettings(dnsServerList=["10.10.0.10"]),
            nicSettingMap=[c.AdapterMapping(adapter=c.IPSettings(
                ip=c.FixedIp(ipAddress=ip), subnetMask="255.255.255.0", gateway=["10.10.10.1"],
                dnsServerList=["10.10.0.10"]))],
            options=c.WinOptions(changeSID=True, deleteAccounts=False))
        task = vm.CustomizeVM_Task(spec)
        while task.info.state in ("queued", "running"):
            time.sleep(2)
        if task.info.state != "success":
            raise RuntimeError(f"customisation of {name} failed: {task.info.error.msg if task.info.error else '?'}")
    finally:
        Disconnect(si)


def _govc(env, *args, check=True):
    return subprocess.run(["govc", *args], env=env, capture_output=True, text=True, check=check)


def login_env(env, user, password):
    """govc reads the guest login from the environment: it never appears on a command line."""
    return {**env, "GOVC_GUEST_LOGIN": f"{user}:{password}"}


def ready(genv, path):
    """True once VMware Tools accept the login (Sysprep reboots the VM several times first).
    C:\\ is readable by any account, also by the employee at offboarding."""
    return _govc(genv, "guest.ls", "-vm", path, "C:\\", check=False).returncode == 0


def run_ps(genv, path, script, what):
    """Uploads a PowerShell script, runs it and deletes it. Raises with the end of its error output."""
    gdir = _govc(genv, "guest.mktemp", "-d", "-vm", path, "-t", "innovatech").stdout.strip()
    with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False) as f:
        f.write(script)
        local = f.name
    try:
        _govc(genv, "guest.upload", "-f", "-vm", path, local, f"{gdir}\\run.ps1")
        res = _govc(genv, "guest.run", "-vm", path, POWERSHELL, "-NoProfile", "-NonInteractive",
                    "-ExecutionPolicy", "Bypass", "-File", f"{gdir}\\run.ps1", check=False)
        if res.returncode != 0:
            raise RuntimeError(f"{what} failed: {(res.stderr or res.stdout).strip()[-500:]}")
        return res.stdout
    finally:
        os.unlink(local)
        _govc(genv, "guest.rmdir", "-r", "-vm", path, gdir, check=False)


def ensure_name(env, genv, path, name, wait):
    """The template's own Sysprep answer file can keep its computer name. Rename and restart before the
    agent is installed, so no restart interrupts the first baseline run."""
    def hostname():
        return _govc(env, "object.collect", "-s", path, "guest.hostName", check=False).stdout.strip()
    if hostname().upper() == name.upper():
        return
    run_ps(genv, path, f"Rename-Computer -NewName '{name}' -Force -WarningAction SilentlyContinue\n"
                       "& shutdown.exe /r /t 20 /c 'Innovatech: new computer name' | Out-Null\n", f"renaming {name}")
    time.sleep(60)
    wait(f"{name} back after the rename", lambda: hostname().upper() == name.upper() and ready(genv, path),
         timeout=900, every=20)


def first_settings(username, password, employee_id, role, activation, region):
    """PowerShell for the first settings: the employee's local account (Users and Remote Desktop
    Users only), remote desktop on, the employee record, and the Systems Manager agent."""
    record = json.dumps({"username": username, "employee_id": employee_id, "role": role})
    return f"""$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$user = '{username}'
$pw = ConvertTo-SecureString '{password}' -AsPlainText -Force
if (Get-LocalUser -Name $user -ErrorAction SilentlyContinue) {{ Set-LocalUser -Name $user -Password $pw }}
else {{ New-LocalUser -Name $user -Password $pw -FullName 'Innovatech employee {employee_id}' -PasswordNeverExpires -AccountNeverExpires | Out-Null }}
$acct = Get-LocalUser -Name $user
# Groups and the member by SID: group names depend on the Windows language.
foreach ($sid in 'S-1-5-32-545', 'S-1-5-32-555') {{
  $g = Get-LocalGroup -SID $sid
  if (-not (Get-LocalGroupMember -Group $g | Where-Object {{ $_.SID -eq $acct.SID }})) {{ Add-LocalGroupMember -Group $g -Member $acct }}
}}
Set-ItemProperty 'HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server' -Name fDenyTSConnections -Value 0
New-Item C:\\ProgramData\\Innovatech -ItemType Directory -Force | Out-Null
Set-Content C:\\ProgramData\\Innovatech\\employee.json -Value '{record}' -Encoding ascii
# vCenter's customisation leaves ImageState at UNDEPLOYABLE after set-up has ended, and the agent
# refuses to start on it (found 2 Dec).
$setup = Get-ItemProperty HKLM:\\SYSTEM\\Setup
if ($setup.SystemSetupInProgress -eq 0 -and $setup.OOBEInProgress -eq 0) {{
  Set-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Setup\\State' -Name ImageState -Value IMAGE_STATE_COMPLETE
}}
$exe = Join-Path $env:TEMP 'AmazonSSMAgentSetup.exe'
for ($i = 1; $i -le 20; $i++) {{
  try {{ Invoke-WebRequest -UseBasicParsing -Uri '{SSM_SETUP.format(region=region)}' -OutFile $exe; break }}
  catch {{ if ($i -eq 20) {{ throw }}; Start-Sleep -Seconds 20 }}
}}
$p = Start-Process $exe -Wait -PassThru -ArgumentList @('/q', '/log', (Join-Path $env:TEMP 'ssm-install.log'),
  'CODE={activation["ActivationCode"]}', 'ID={activation["ActivationId"]}', 'REGION={region}')
Remove-Item $exe -Force
if ($p.ExitCode -ne 0) {{ throw "Systems Manager agent set-up ended with $($p.ExitCode)" }}
Start-Service AmazonSSMAgent
"""


def pack_files(gdir, username):
    """PowerShell, run as the employee: the work folders of the employee's profile go into the same
    .tar.gz layout as on Ubuntu (<user>/<folder>/...), so the restore script works for both. Windows'
    tar.exe cannot rename paths, so robocopy first copies the folders under <user> in a staging folder
    inside gdir (removed with it). No profile yet (never signed in): an empty <user> folder."""
    folders = ", ".join(f"'{f}'" for f in ARCHIVE_FOLDERS)
    return f"""$ErrorActionPreference = 'Stop'
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$profileDir = (Get-ItemProperty "HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\ProfileList\\$sid" -ErrorAction SilentlyContinue).ProfileImagePath
$stage = Join-Path '{gdir}' 'stage'
$dest = Join-Path $stage '{username}'
New-Item $dest -ItemType Directory -Force | Out-Null
if ($profileDir) {{
  foreach ($f in @({folders})) {{
    $src = Join-Path $profileDir $f
    if (-not (Test-Path $src)) {{ continue }}
    # /XJ skips the hidden legacy junctions (My Music and the like) that deny listing.
    & robocopy.exe $src (Join-Path $dest $f) /E /XJ /R:1 /W:1 /NP /NFL /NDL /NJH /NJS | Out-Null
    if ($LASTEXITCODE -ge 8) {{ throw "copying $f ended with robocopy code $LASTEXITCODE" }}
  }}
}}
& tar.exe -czf '{gdir}\\files.tar.gz' -C $stage '{username}'
exit $LASTEXITCODE
"""
