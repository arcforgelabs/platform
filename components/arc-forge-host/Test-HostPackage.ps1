#Requires -Version 7.4
# Exercise the packaged intake in separate processes without registering a service.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$BuildDirectory)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$rehearsalBox = & "$PSScriptRoot/Get-RehearsalBox.ps1"
$PSNativeCommandUseErrorActionPreference = $false
$package = & "$PSScriptRoot/New-HostPackage.ps1" -OutputDirectory $BuildDirectory
$root = Join-Path (Split-Path -Parent $package.Path) 'test'
[IO.Compression.ZipFile]::ExtractToDirectory($package.Path, $root)
$manifest = Get-Content -Raw -LiteralPath "$root/manifest.json" | ConvertFrom-Json -AsHashtable
foreach ($file in $manifest.files.Keys) {
    if ((Get-FileHash -LiteralPath "$root/$file").Hash -cne $manifest.files[$file]) { throw 'Copy failed.' }
}
$null = [IO.Directory]::CreateDirectory("$root/inbox")
$null = [IO.Directory]::CreateDirectory("$root/staged")
function Test-Scan([int]$Expected) {
    & "$root/ArcForgeHost.exe" check $root
    if ($LASTEXITCODE -ne $Expected) { throw "Expected $Expected, got $LASTEXITCODE" }
}
function Write-Order($Order) {
    $Order | ConvertTo-Json | Set-Content -LiteralPath "$root/inbox/$($Order.operation_id).json"
}
$computer = [guid]::NewGuid().ToString()
$enrollment = @{ account_id='c7k2mq'; computer_id=$computer; generation=2; enabled=$true }
$order = @{account_id='c7k2mq'; computer_id=$computer; generation=2; box_id='b7k2mq'; operation_id=[guid]::NewGuid().ToString(); offer_id='team'}
Write-Order $order
Test-Scan 2
$enrollment | ConvertTo-Json | Set-Content -LiteralPath "$root/enrollment.json"
Test-Scan 0
$receipt = "$root/staged/$($order.operation_id).json"
$before = (Get-FileHash -LiteralPath $receipt).Hash
Test-Scan 0
$order.offer_id = 'team-max'
Write-Order $order
Test-Scan 2
if ((Get-FileHash -LiteralPath $receipt).Hash -cne $before) { throw 'Replay changed a receipt.' }
$order.offer_id = 'team'
Write-Order $order
$order.operation_id = [guid]::NewGuid().ToString()
$order.box_id = 'b7k2mr'
foreach ($change in @(@{generation=1}, @{account_id='c7k2mr'}, @{computer_id=[guid]::NewGuid().ToString()},
    @{box_id=$rehearsalBox}, @{offer_id='arbitrary'}, @{command='unexpected'})) {
    $bad = $order.Clone()
    foreach ($key in $change.Keys) { $bad[$key] = $change[$key] }
    Write-Order $bad
    Test-Scan 2
    if (Test-Path -LiteralPath "$root/staged/$($order.operation_id).json") { throw 'Rejected order was staged.' }
}
Write-Order $order
$enrollment.enabled = $false
$enrollment | ConvertTo-Json | Set-Content -LiteralPath "$root/enrollment.json"
Test-Scan 2
if (Test-Path -LiteralPath "$root/staged/$($order.operation_id).json") { throw 'Revoked enrollment accepted.' }
$enrollment.enabled = $true
$enrollment | ConvertTo-Json | Set-Content -LiteralPath "$root/enrollment.json"
Test-Scan 0
if (@(Get-ChildItem -LiteralPath "$root/staged").Count -ne 2) { throw 'Expected one receipt per Gateway.' }
'PASS two orders across restarts, conflict, missing enrollment, six malformed orders and revocation.'
$package
