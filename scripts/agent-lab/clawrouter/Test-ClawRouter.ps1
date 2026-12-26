# Run from PowerShell 7 on the Windows lab workstation.
[CmdletBinding()]
param(
  [ValidateSet('Status','Offline')][string]$Mode = 'Status',
  [string]$Repo = (Join-Path $PSScriptRoot '../../..'),
  [ValidatePattern('^[0-9a-f]{40}$')][string]$Commit = '5d5471d5a99589cf6aac989fe6ad2e3be20151b7'
)
$ErrorActionPreference = 'Stop'
function Invoke-LabBash([string]$Body, [string[]]$Parameters = @()) {
  ($Body.Replace("`r","") + "`nexit 0`n") | wsl.exe -d Ubuntu -u arcforge-local-pilot -- bash -s -- @Parameters
  if ($LASTEXITCODE -ne 0) { throw "Lab check failed with exit code $LASTEXITCODE. See the first error above." }
}
if ($Mode -eq 'Status') {
  Invoke-LabBash @"
set -euo pipefail
date -u
systemctl is-active platform-lab-router platform-lab-router-studio platform-lab-billing
ss -ltn | grep -E ':(32886|32919|32920|18951|18952|18953) '
curl -fsS --max-time 5 http://127.0.0.1:32919/health | grep -x ready
curl -fsS --max-time 5 http://127.0.0.1:32920/health | grep -x ready
test -S /run/arc-billing/billing.sock
echo 'Billing socket present'
sha256sum /opt/arc-router-lab/native-au.mjs
if test -r /usr/local/lib/arc-billing/service.cjs; then
  sha256sum /usr/local/lib/arc-billing/service.cjs
fi
"@
  return
}
$work = [IO.Path]::GetTempPath()

$archive = Join-Path $work ("native-" + [guid]::NewGuid().ToString('N') + '.tar')
try {
  Write-Host "Testing Platform $Commit"
  git -C $Repo archive --format=tar "--output=$archive" $Commit scripts/agent-lab scripts/billing scripts/clawrouter
  if ($LASTEXITCODE -ne 0) { throw 'Cannot export the selected commit from the local repository.' }
  $source = wsl.exe -d Ubuntu -- wslpath -u ($archive.Replace('\','/'))
  if ($LASTEXITCODE -ne 0) { throw 'Cannot resolve source path in Ubuntu.' }
  $handoff = wsl.exe -d Ubuntu -- wslpath -u ($env:USERPROFILE.Replace('\','/') + '/.codex/handoffs/platform6-au-20261224')
  if ($LASTEXITCODE -ne 0) { throw 'Cannot resolve handoff in Ubuntu.' }
  $body = @'
set -euo pipefail
test "$(id -u)" -ne 0
umask 077
tmp=$(mktemp -d /tmp/arc-meter-test.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
export PATH=/opt/arc-agent-lab/current:/usr/local/bin:/usr/bin:/bin
echo "Builder $(node -v)"
cd "$2"
sha256sum -c SHA256SUMS
tar -xf "$1" -C "$tmp"
git -c advice.detachedHead=false clone -q clawrouter.bundle "$tmp/router"
cp package.json package-lock.json "$tmp/"
cd "$tmp/router"
git checkout -q --detach f39c7dc32f0aebfbf9925bcf6d322b76b2a556b9
mkdir deps
cp ../package*.json deps/
node /opt/arc-support-lab-ui/node_modules/npm/bin/npm-cli.js ci --prefix deps --offline --no-audit --no-fund --ignore-scripts
ln -s deps/node_modules node_modules
cd "$tmp"
bash scripts/agent-lab/build-native "$tmp/router"
export PATH=/opt/arc-agent-lab:/usr/local/bin:/usr/bin:/bin
echo "Runtime $(node -v)"
node --test scripts/billing/bedrock-meter.test.mjs scripts/billing/cloudflare-ember.test.mjs scripts/agent-lab/native-receipt.test.mjs
node scripts/agent-lab/meter-latency.mjs
cd /home/arcforge-local-pilot/.cache/arc-console/x64/full-app
for host in bbc123 bst234; do
  for mode in json stream; do
    args=()
    if [[ $host == bst234 ]]; then args+=(--direct); fi
    if [[ $mode == stream ]]; then args+=(--stream); fi
    echo "Testing $host $mode ${args[*]}"
    LAB_ROUTER_HOST=$host node "$tmp/scripts/agent-lab/router.mjs" --check-bedrock "$tmp/router/worker/generated/au.mjs" "${args[@]}"
  done
done
echo 'Offline checks passed. No running services changed.'

'@
  Invoke-LabBash $body @($source,$handoff)
} finally {
  if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive }
}
