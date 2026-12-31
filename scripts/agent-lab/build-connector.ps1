# Build as the checkout owner. The WSL installer only consumes local output.
$ErrorActionPreference = 'Stop'
Push-Location "$PSScriptRoot/../.."
try {
    python -BI scripts/platform-core.py materialize plugins
    if ($LASTEXITCODE -ne 0) { throw 'Could not load pinned plugin sources.' }
    Set-Location -LiteralPath 'extensions/connector'
    npm.cmd ci
    if ($LASTEXITCODE -ne 0) { throw 'Connector dependency installation failed.' }
    npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Connector build failed.' }
} finally {
    Pop-Location
}
