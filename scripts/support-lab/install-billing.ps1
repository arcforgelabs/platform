# Trusted Windows checkout only. No provider secrets in build inputs.
param([Parameter(Mandatory)][ValidatePattern('^price_[A-Za-z0-9]+$')][string]$PriceId)
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$true
$dir="$env:LOCALAPPDATA\ArcForge\BillingSandbox"
if (!(Test-Path "$dir\sandbox.dpapi")) { throw 'Save the Windows sandbox bindings first.' }
Push-Location "$PSScriptRoot/../.."
try {
  python -BI scripts/platform-core.py materialize ui
  if ($LASTEXITCODE -ne 0) { throw 'Could not assemble pinned console sources.' }
} finally { Pop-Location }
Push-Location "$PSScriptRoot/../../ui"
try {
  node -e "require('./node_modules/.pnpm/esbuild@0.28.2/node_modules/esbuild').buildSync({entryPoints:['e2e/billing-service.mjs'],bundle:true,platform:'node',format:'cjs',loader:{'.sql':'text'},outfile:process.env.LOCALAPPDATA+'/ArcForge/BillingSandbox/service.cjs'})"
  Copy-Item "$PSScriptRoot/bind-billing.ps1" -Destination "$dir/bind-billing.ps1"
  Set-Content -LiteralPath "$dir/price" -Value $PriceId -Encoding ascii
  $bundle=wsl.exe -d Ubuntu -u root -e wslpath -u "$dir\service.cjs"
  wsl.exe -d Ubuntu -u root -- bash ../scripts/support-lab/install-billing "$bundle"
} finally { Pop-Location }
