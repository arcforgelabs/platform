# Bootstrap a Windows workstation once, so the forge server can manage it with
# Ansible over SSH (platform#173, docs/workstations.md). Samuel runs it on the
# device in an Administrator PowerShell, after the device has joined the
# tailnet:
#
#   powershell -ExecutionPolicy Bypass -File scripts\workstation\bootstrap-windows.ps1
#
# It makes the local administrator `platform-deploy`, which logs in only with
# the forge server's workstation key, from tailnet addresses. Its password is
# random and never stored or shown. It also makes sure OpenSSH Server runs.
# Undo: Remove-LocalUser platform-deploy, and remove its line from
# C:\ProgramData\ssh\administrators_authorized_keys.
$ErrorActionPreference = 'Stop'
$user = 'platform-deploy'
$pub = Join-Path $PSScriptRoot '..\..\ansible\roles\workstation\files\workstation-deploy.pub'

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Run as Administrator.' }
if (-not (Test-Path $pub)) { throw "$pub is missing; the forge server's key comes first." }
$key = (Get-Content $pub -Raw).Trim()
if (-not $key.StartsWith('ssh-ed25519 ')) { throw "$pub is not an ed25519 public key." }

if (-not (Get-Service sshd -ErrorAction SilentlyContinue)) {
    Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0 | Out-Null
}
Set-Service sshd -StartupType Automatic
Start-Service sshd

if (-not (Get-LocalUser $user -ErrorAction SilentlyContinue)) {
    $bytes = New-Object byte[] 48
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $password = ConvertTo-SecureString ([Convert]::ToBase64String($bytes)) -AsPlainText -Force
    New-LocalUser -Name $user -Password $password -PasswordNeverExpires -AccountNeverExpires `
        -Description 'Forge server Ansible (platform#173)' | Out-Null
    Remove-Variable password, bytes
}
if (-not (Get-LocalGroupMember Administrators | Where-Object Name -like "*\$user")) {
    Add-LocalGroupMember -Group Administrators -Member $user
}

# Members of Administrators log in with this file, not their own profile's.
$auth = 'C:\ProgramData\ssh\administrators_authorized_keys'
$line = "from=""100.64.0.0/10,fd7a:115c:a1e0::/48"" $key"
$existing = if (Test-Path $auth) { Get-Content $auth } else { @() }
if ($existing -notcontains $line) { Add-Content -Path $auth -Value $line -Encoding ascii }
icacls $auth /inheritance:r /grant 'Administrators:F' /grant 'SYSTEM:F' | Out-Null

Write-Output "bootstrap-windows: $user is ready on $env:COMPUTERNAME."
