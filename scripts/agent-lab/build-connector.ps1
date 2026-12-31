# Build as the checkout owner. The WSL installer only consumes local output.
$ErrorActionPreference = 'Stop'
Push-Location "$PSScriptRoot/../.."
try {
    if (!(Test-Path -LiteralPath 'extensions/connector/src/index.ts' -PathType Leaf)) {
        throw 'Missing Connector source in Platform checkout.'
    }
    Set-Location -LiteralPath 'extensions/connector'
    npm.cmd ci
    if ($LASTEXITCODE -ne 0) { throw 'Connector dependency installation failed.' }
    npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Connector build failed.' }
} finally {
    Pop-Location
}
