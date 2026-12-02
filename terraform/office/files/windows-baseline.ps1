# Windows workstation baseline (P3-02) and application policy (P3-03): the Windows counterpart of
# ansible/roles/workstation for the office roles. State Manager runs it as SYSTEM when the desktop
# registers and every 30 minutes after; the onboarding workflow lifts the quarantine on fw01 only after
# it has succeeded. ssm.tf puts "$AppRole = '<role>'" in front of this file.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$RdpSources = '10.50.10.0/23'   # guacd in the k3s cluster (app subnets), through the VPN
$Packages = @{                  # Chocolatey packages per role; those of the other roles are removed
  'hr'      = @('libreoffice-fresh', 'thunderbird')
  'finance' = @('libreoffice-fresh', 'gnucash')
}
$Pf, $Pf86 = $env:ProgramFiles, ${env:ProgramFiles(x86)}
$Tools = @{                     # icons on the desktop and pins on the taskbar, in this order
  'hr'      = [ordered]@{ 'LibreOffice Writer' = @("$Pf\LibreOffice\program\swriter.exe")
                          'Thunderbird'        = @("$Pf\Mozilla Thunderbird\thunderbird.exe", "$Pf86\Mozilla Thunderbird\thunderbird.exe") }
  'finance' = [ordered]@{ 'LibreOffice Calc'   = @("$Pf\LibreOffice\program\scalc.exe")
                          'GnuCash'            = @("$Pf\gnucash\bin\gnucash.exe", "$Pf86\gnucash\bin\gnucash.exe") }
}
$Common = [ordered]@{ 'Microsoft Edge' = @("$Pf86\Microsoft\Edge\Application\msedge.exe", "$Pf\Microsoft\Edge\Application\msedge.exe")
                      'File Explorer'  = @("$env:WINDIR\explorer.exe") }
if (-not $Packages.ContainsKey($AppRole)) { throw "no Windows baseline for role '$AppRole'" }
$Data = 'C:\ProgramData\Innovatech'
$Employee = Get-Content "$Data\employee.json" -Raw | ConvertFrom-Json   # written by mgmt01 at creation

# Firewall on for every profile; inbound remote desktop only from Guacamole, with NLA and TLS.
Set-NetFirewallProfile -All -Enabled True -DefaultInboundAction Block -DefaultOutboundAction Allow
Get-NetFirewallRule -Name 'RemoteDesktop-UserMode-In-TCP', 'RemoteDesktop-UserMode-In-UDP' -ErrorAction SilentlyContinue |
  Set-NetFirewallRule -Enabled True -Profile Any -RemoteAddress $RdpSources
$ts = 'HKLM:\System\CurrentControlSet\Control\Terminal Server'
Set-ItemProperty $ts -Name fDenyTSConnections -Value 0
Set-ItemProperty "$ts\WinStations\RDP-Tcp" -Name UserAuthentication -Value 1
Set-ItemProperty "$ts\WinStations\RDP-Tcp" -Name SecurityLayer -Value 2

# Security updates: download and install automatically at 03:00, no restart while someone is signed in.
$au = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU'
New-Item $au -Force | Out-Null
foreach ($kv in @{ NoAutoUpdate = 0; AUOptions = 4; ScheduledInstallDay = 0; ScheduledInstallTime = 3; NoAutoRebootWithLoggedOnUsers = 1 }.GetEnumerator()) {
  Set-ItemProperty $au -Name $kv.Key -Value $kv.Value -Type DWord
}
try { Set-MpPreference -DisableRealtimeMonitoring $false } catch { Write-Output "Defender: $($_.Exception.Message)" }

# A desktop VM never sleeps: a sleeping guest drops its Systems Manager link and the remote desktop
# (ws-1 and ws-3 went to standby 30 to 60 minutes after creation, 2 Dec).
& powercfg.exe /change standby-timeout-ac 0
& powercfg.exe /change hibernate-timeout-ac 0
& powercfg.exe /hibernate off

# The employee signs in through Guacamole only: no first-sign-in animation or privacy wizard covering
# the remote desktop (the Ubuntu baseline skips GNOME's wizard for the same reason).
New-Item 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\OOBE' -Force | Out-Null
Set-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\OOBE' -Name DisablePrivacyExperience -Value 1 -Type DWord
Set-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' -Name EnableFirstLogonAnimation -Value 0 -Type DWord

# Applications of this role (Chocolatey, the Windows counterpart of apt); other roles' are removed.
$choco = 'C:\ProgramData\chocolatey\bin\choco.exe'
if (-not (Test-Path $choco)) {
  Invoke-Expression ((New-Object Net.WebClient).DownloadString('https://community.chocolatey.org/install.ps1'))
}
function Invoke-Choco([string[]]$Arguments) {
  & $choco @Arguments --yes --no-progress --limit-output | Out-Null
  if ($LASTEXITCODE -notin 0, 1641, 3010) { throw "choco $($Arguments -join ' ') ended with $LASTEXITCODE" }
}
foreach ($p in $Packages[$AppRole]) {
  if (-not (& $choco list --exact $p --limit-output)) { Invoke-Choco @('install', $p) }
}
$others = $Packages.Values | ForEach-Object { $_ } | Sort-Object -Unique | Where-Object { $_ -notin $Packages[$AppRole] }
foreach ($p in $others) {
  if (& $choco list --exact $p --limit-output) { Invoke-Choco @('uninstall', $p) }
}

# The tools of the role on the desktop and the taskbar. Only these icons on the shared desktop; the
# taskbar layout applies to the employee's profile, which Windows creates at the first sign-in.
$shell = New-Object -ComObject WScript.Shell
$menu = "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\Innovatech"
New-Item $menu -ItemType Directory -Force | Out-Null
$pins = @()
$all = [ordered]@{}
foreach ($t in $Tools[$AppRole].GetEnumerator()) { $all[$t.Key] = $t.Value }
foreach ($t in $Common.GetEnumerator()) { $all[$t.Key] = $t.Value }
# Only shortcuts that are wrong are touched: with the employee signed in, Windows denies deleting a
# shortcut on the desktop in use, and a delete-all on every run failed the baseline (2 Dec).
foreach ($dir in $menu, 'C:\Users\Public\Desktop') {
  Get-ChildItem $dir -Filter *.lnk | Where-Object { -not $all.Contains($_.BaseName) } | Remove-Item -Force
}
foreach ($t in $all.GetEnumerator()) {
  $exe = $t.Value | Where-Object { Test-Path $_ } | Select-Object -First 1
  if (-not $exe) { throw "$($t.Key) is not installed" }
  foreach ($dir in $menu, 'C:\Users\Public\Desktop') {
    $lnk = $shell.CreateShortcut("$dir\$($t.Key).lnk")
    if ($lnk.TargetPath -ne $exe) { $lnk.TargetPath = $exe; $lnk.Save() }
  }
  $pins += "        <taskbar:DesktopApp DesktopApplicationLinkPath=`"%ALLUSERSPROFILE%\Microsoft\Windows\Start Menu\Programs\Innovatech\$($t.Key).lnk`" />"
}
$layout = @"
<?xml version="1.0" encoding="utf-8"?>
<LayoutModificationTemplate xmlns="http://schemas.microsoft.com/Start/2014/LayoutModification" xmlns:defaultlayout="http://schemas.microsoft.com/Start/2014/FullDefaultLayout" xmlns:start="http://schemas.microsoft.com/Start/2014/StartLayout" xmlns:taskbar="http://schemas.microsoft.com/Start/2014/TaskbarLayout" Version="1">
  <CustomTaskbarLayoutCollection PinListPlacement="Replace">
    <defaultlayout:TaskbarLayout>
      <taskbar:TaskbarPinList>
$($pins -join "`r`n")
      </taskbar:TaskbarPinList>
    </defaultlayout:TaskbarLayout>
  </CustomTaskbarLayoutCollection>
</LayoutModificationTemplate>
"@
$shellDir = 'C:\Users\Default\AppData\Local\Microsoft\Windows\Shell'
New-Item $shellDir -ItemType Directory -Force | Out-Null
Set-Content "$shellDir\LayoutModification.xml" -Value $layout -Encoding UTF8

# Only the employee's account signs in, without administrator rights. The template's accounts and the
# built-in Administrator (used once by mgmt01 for the first settings) are disabled, as the Ubuntu
# baseline locks the template login; no automatic sign-in and no stored sign-in password.
$admins = Get-LocalGroup -SID 'S-1-5-32-544'
$acct = Get-LocalUser -Name $Employee.username
if (Get-LocalGroupMember -Group $admins | Where-Object { $_.SID -eq $acct.SID }) {
  Remove-LocalGroupMember -Group $admins -Member $acct
}
Get-LocalUser | Where-Object { $_.Enabled -and $_.Name -ne $Employee.username } | Disable-LocalUser
$wl = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon'
Set-ItemProperty $wl -Name AutoAdminLogon -Value '0'
Remove-ItemProperty $wl -Name DefaultPassword -ErrorAction SilentlyContinue

# Compliance record (evidence for the device-posture gate)
Set-Content "$Data\compliance" -Encoding ascii -Value @(
  "app_role=$AppRole", 'baseline=ok', "checked=$((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'))")
Write-Output "baseline ok for $AppRole"
