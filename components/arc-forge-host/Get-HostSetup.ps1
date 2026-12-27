#Requires -Version 7.4
# Read-only setup preview. No sign-in, registration, file creation or feature changes.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Storage,
    [ValidateRange(1,65535)][int]$KeepMemoryGiB = 4,
    [ValidateRange(1,65535)][int]$KeepDiskGB = 20
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$provider = $drive = $null
if (!$IsWindows) { throw 'Use Windows with Hyper-V.' }
$path = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Storage, [ref]$provider, [ref]$drive)
if ($provider.Name -ne 'FileSystem') { throw 'Choose a local file system folder.' }
$volume = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($path))
if ($volume.DriveType -ne 'Fixed' -or $path -eq $volume.RootDirectory.FullName -or
    [IO.File]::Exists($path)) { throw 'Select a folder on a fixed local drive.' }
# Only the final release can approve a path and provision access to it.
$catalogue = Join-Path $PSScriptRoot 'plans.json'
if (!(Test-Path -LiteralPath $catalogue)) { $catalogue = Join-Path $PSScriptRoot '../../ui/gateway-plans.json' }
$plans = Get-Content -Raw -LiteralPath $catalogue | ConvertFrom-Json -AsHashtable
$driver = Import-Module (Join-Path $PSScriptRoot 'ArcForgeHost.psm1') -AsCustomObject -Force
$capacity = $null
$reason = $null
try { $capacity = $driver.'Get-ArcForgeCapacity'($volume.RootDirectory.FullName) }
catch { $reason = 'Could not read Hyper-V capacity. Check that Hyper-V is running and available to this account.' }
$sizes = foreach ($key in $plans.Keys) {
    $size = $plans[$key]
    $disk = $size.systemGB + 40
    $fits = $null -ne $capacity -and $capacity.Processors -ge $size.cpu -and
        $capacity.FreeMemory -ge ($size.memoryGiB + $KeepMemoryGiB) * 1GB -and
        $capacity.FreeDisk -ge ($disk + $KeepDiskGB) * 1000000000L
    [pscustomobject]@{ Offer = $key; CPUs = $size.cpu; MemoryGiB = $size.memoryGiB; DiskGB = $disk; Fits = $fits }
}
[pscustomobject]@{
    Preview = $true
    Storage = $path
    KeepMemoryGiB = $KeepMemoryGiB
    KeepDiskGB = $KeepDiskGB
    Plans = @($sizes)
    CapacityWarning = $reason
    Effects = @(
        'The release will add a Windows service that starts before sign-in.'
        'Hyper-V must be available. Turning it on may require a restart.'
        'Each Gateway uses its own virtual machine and two disks. Keep the computer on.'
        'Removing Host must keep existing Gateway disks until you choose to remove them.'
    )
}
