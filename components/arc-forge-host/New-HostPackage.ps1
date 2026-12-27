#Requires -Version 7.4
# Build an unsigned MSIX for inspection only. Never register the service or write to Program Files.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$OutputDirectory)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$provider = $drive = $null
if (!$IsWindows -or [Runtime.InteropServices.RuntimeInformation]::ProcessArchitecture -ne 'X64') { throw 'Use the x64 Windows .NET 10 SDK.' }
$packer = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits/10/bin/10.0.26100.0/x64/makeappx.exe'
if (!(Test-Path -LiteralPath $packer)) { throw 'The Windows 10.0.26100.0 SDK is required.' }
$root = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory, [ref]$provider, [ref]$drive)
if ($provider.Name -ne 'FileSystem') { throw 'Choose a local file system folder.' }
if (Test-Path -LiteralPath $root) { throw 'Choose a new build directory.' }
$payload = Join-Path $root 'payload'
$project = Join-Path $PSScriptRoot 'service'
# No network package source. The project references only locally available SDK files.
$certificateSetting = $env:DOTNET_GENERATE_ASPNET_CERTIFICATE
$workloadSetting = $env:DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE
try {
    $env:DOTNET_GENERATE_ASPNET_CERTIFICATE = 'false'
    $env:DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE = '1'
    dotnet publish "$project/ArcForgeHost.csproj" -c Release --source $project --artifacts-path "$root/build" -o $payload -p:DebugType=None | Out-Host
    if ($LASTEXITCODE) { throw 'Host publish failed.' }
} finally {
    $env:DOTNET_GENERATE_ASPNET_CERTIFICATE = $certificateSetting
    $env:DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE = $workloadSetting
}
Copy-Item -LiteralPath "$PSScriptRoot/Get-HostSetup.ps1" -Destination $payload
Copy-Item -LiteralPath "$PSScriptRoot/../../ui/public/icon-192.png" -Destination "$payload/Icon.png"
Copy-Item -LiteralPath "$project/AppxManifest.xml" -Destination $payload
$files = Get-ChildItem -LiteralPath $payload -File | Sort-Object Name
$hashes = [ordered]@{}
foreach ($item in $files) { $hashes[$item.Name] = (Get-FileHash -LiteralPath $item.FullName).Hash }
foreach ($name in 'ArcForgeHost.exe','ArcForgeHost.dll','ArcForgeHost.psm1','plans.json','Get-HostSetup.ps1') {
    if (!$hashes.Contains($name)) { throw "Package is missing $name" }
}
$manifest = [ordered]@{
    schema = 1
    release = 'unsigned-preview'
    service = 'ArcForgeHost'
    runtime = '.NET 10 for Windows'
    files = $hashes
}
$manifest | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath "$payload/manifest.json" -Encoding utf8NoBOM
$archive = Join-Path $root 'ArcForgeHost-preview.msix'
& $packer pack /d $payload /p $archive /no | Out-Host
if ($LASTEXITCODE) { throw 'Host MSIX validation failed.' }
Get-FileHash -LiteralPath $archive
