# Set RustDesk options to the wanted values (workstation role, platform#173).
#   rustdesk-options.ps1 [-Check] -Options 'key=value;key=value'
# Prints "CHANGED key" for each key that differs (set unless -Check), then
# restarts the RustDesk service if it changed one. It never reads or prints
# the password or the two-factor secret.
param(
    [switch]$Check,
    [Parameter(Mandatory = $true)][string]$Options
)
$ErrorActionPreference = 'Stop'
$exe = 'C:\Program Files\RustDesk\rustdesk.exe'
if (-not (Test-Path $exe)) { throw "RustDesk is not installed at $exe" }

function Get-RustDeskOption([string]$Key) {
    # rustdesk.exe is a GUI program: Out-String waits for its output.
    ((& $exe --option $Key | Out-String).Trim() -split "`r?`n")[-1]
}

$changed = $false
foreach ($pair in $Options.Split(';')) {
    $key, $want = $pair.Split('=', 2)
    if ((Get-RustDeskOption $key) -ne $want) {
        Write-Output "CHANGED $key"
        $changed = $true
        if (-not $Check) {
            & $exe --option $key $want | Out-Null
            if ((Get-RustDeskOption $key) -ne $want) { throw "$key did not take" }
        }
    }
}
if ($changed -and -not $Check) { Restart-Service -Name RustDesk }
