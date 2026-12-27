#Requires -Version 7.4
# Packaging step for a trusted Windows release or an isolated staging directory.
# Installs only the driver. No service registration, secrets or VM creation.
[CmdletBinding(SupportsShouldProcess)]
param([string]$Destination = (Join-Path ([Environment]::GetFolderPath('ProgramFiles')) 'Arc Forge Host'))

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if (!$IsWindows) { throw 'This package requires Windows.' }
$root = [IO.Path]::GetFullPath($Destination)
$files = [ordered]@{
    'ArcForgeHost.psm1' = (Join-Path $PSScriptRoot 'ArcForgeHost.psm1')
    'plans.json' = (Join-Path $PSScriptRoot '../../ui/gateway-plans.json')
}
$hashes = foreach ($path in $files.Values) { (Get-FileHash -LiteralPath $path).Hash }
$version = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::ASCII.GetBytes(($hashes -join ''))))
$target = Join-Path $root $version
function Confirm-Package([string]$Directory) {
    $index = 0
    foreach ($file in $files.Keys) {
        $installed = Join-Path $Directory $file
        if ((Get-FileHash -LiteralPath $installed).Hash -cne $hashes[$index++]) {
            throw 'Driver contents changed. Leave the previous release active.'
        }
    }
}
if (!(Test-Path -LiteralPath $target)) {
    if (!$PSCmdlet.ShouldProcess($target, 'Stage Arc Forge Host driver and Team sizes')) { return }
    $stage = Join-Path $root ([guid]::NewGuid().ToString())
    $null = [IO.Directory]::CreateDirectory($stage)
    foreach ($file in $files.Keys) {
        [IO.File]::Copy($files[$file], (Join-Path $stage $file), $false)
    }
    Confirm-Package $stage
    [IO.Directory]::Move($stage, $target)
}
Confirm-Package $target
Join-Path $target 'ArcForgeHost.psm1'
