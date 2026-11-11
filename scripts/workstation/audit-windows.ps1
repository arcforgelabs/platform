# Read-only audit of a Windows workstation against the recommended setup (platform#201).
#
#   powershell -NoProfile -File scripts\workstation\audit-windows.ps1 > audit.json
#
# It changes nothing. As a normal user it reads what that user can read; facts
# that need an administrator (TPM) are null. Prints one JSON object for
# scripts/workstation/setup-check.py. It never prints a key, a recovery
# password or a serial number.
$ErrorActionPreference = 'SilentlyContinue'

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    (New-Object Security.Principal.WindowsPrincipal $id).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
$admin = Test-Admin

# BitLocker per fixed volume. As an administrator, Get-BitLockerVolume; else
# the shell's BitLockerProtection property (1 = on, 3 = encrypting, 5 = on and
# unlocked; anything else is not protected).
$plain = @()
$volumes = Get-Volume | Where-Object { $_.DriveType -eq 'Fixed' -and $_.DriveLetter -and $_.FileSystem }
foreach ($v in $volumes) {
    $letter = "$($v.DriveLetter):"
    $on = $null
    if ($admin) {
        $b = Get-BitLockerVolume -MountPoint $letter
        if ($b) { $on = ($b.ProtectionStatus -eq 'On') }
    }
    if ($null -eq $on) {
        $shell = New-Object -ComObject Shell.Application
        $p = $shell.NameSpace(17).ParseName($letter).ExtendedProperty('System.Volume.BitLockerProtection')
        if ($null -ne $p) { $on = @(1, 3, 5) -contains [int]$p }
    }
    if ($on -eq $false) {
        $plain += [ordered]@{ path = $letter; fstype = $v.FileSystem; size_gb = [math]::Round($v.Size / 1e9); mounts = @($letter) }
    }
}

$sb = Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\SecureBoot\State' -Name UEFISecureBootEnabled
$tpm = $null
if ($admin) { $t = Get-CimInstance -Namespace root/cimv2/security/microsofttpm -ClassName Win32_Tpm; if ($t) { $tpm = $t.SpecVersion -like '2.0*' } }

$fw = Get-NetFirewallProfile
$fwOn = [bool]($fw -and -not ($fw | Where-Object { -not $_.Enabled -or $_.DefaultInboundAction -eq 'Allow' }))

# Automatic updates: off only if policy says NoAutoUpdate = 1.
$au = Get-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -Name NoAutoUpdate
$autoUpdates = -not ($au -and $au.NoAutoUpdate -eq 1)

$tags = @(); $tsRunning = $false
$ts = Get-Command tailscale
if ($ts) {
    $st = & tailscale status --json | ConvertFrom-Json
    if ($st) { $tsRunning = $st.BackendState -eq 'Running'; if ($st.Self.Tags) { $tags = @($st.Self.Tags | Sort-Object) } }
}

$agents = @()
foreach ($svc in @(@('WazuhSvc', 'wazuh-agent'), @('Alloy', 'alloy'))) {
    $s = Get-Service -Name $svc[0]
    if ($s -and $s.Status -eq 'Running') { $agents += $svc[1] }
}

$tools = @('git', 'gh', 'python', 'winget', 'tailscale', 'rustdesk', 'claude', 'codex') | Where-Object { Get-Command $_ }
$rustdesk = (Test-Path "$env:ProgramFiles\RustDesk\rustdesk.exe") -or [bool](Get-Command rustdesk)
$os = Get-CimInstance Win32_OperatingSystem
$cs = Get-CimInstance Win32_ComputerSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$gpus = @(Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name })

[ordered]@{
    schema                = 'arc-forge-workstation-audit/v1'
    taken_at              = (Get-Date).ToUniversalTime().ToString('s') + '+00:00'
    as_root               = $admin
    os                    = 'windows'
    hostname              = $env:COMPUTERNAME.ToLower()
    os_id                 = 'windows'
    os_version            = "$($os.Version)"
    os_caption            = $os.Caption
    hardware              = [ordered]@{ sys_vendor = $cs.Manufacturer; product_name = $cs.Model; cpu = $cpu.Name; memory_gib = [math]::Round($cs.TotalPhysicalMemory / 1GB); gpus = $gpus }
    plain_partitions      = @($plain)
    secure_boot           = if ($sb) { $sb.UEFISecureBootEnabled -eq 1 } else { $false }
    tpm2                  = $tpm
    firewall_on           = $fwOn
    auto_security_updates = $autoUpdates
    tailscale_running     = $tsRunning
    tailscale_tags        = @($tags)
    security_agents       = @($agents)
    tools_present         = @($tools)
    rustdesk_present      = $rustdesk
} | ConvertTo-Json -Depth 5
