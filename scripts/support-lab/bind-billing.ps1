# Installed under LocalAppData by install-billing.ps1. No preview process
# inherits provider keys. Send them directly to systemd-creds on stdin.
$ErrorActionPreference = 'Stop'
try {
  $sealed = ConvertTo-SecureString ([IO.File]::ReadAllText("$PSScriptRoot/sandbox.dpapi"))
  $config = ConvertFrom-SecureString $sealed -AsPlainText | ConvertFrom-Json
  if ($config.stripeKey -cnotmatch '^(sk|rk)_test_[A-Za-z0-9]+$' -or
      $config.stripeAccount -cnotmatch '^acct_[A-Za-z0-9]+$' -or
      !$config.metronomeSandboxKey) { throw 'Missing test configuration' }
  $price = [IO.File]::ReadAllText("$PSScriptRoot/price").Trim()
  if ($price -cnotmatch '^price_[A-Za-z0-9]+$') { throw 'Invalid test price' }
  $config | Add-Member -NotePropertyName priceId -NotePropertyValue $price
  $config | ConvertTo-Json -Compress |
    & "$env:SystemRoot\System32\wsl.exe" -d Ubuntu -u root -- /usr/bin/systemd-creds encrypt --with-key=host --name=sandbox - /run/arc-billing-key/sandbox.cred
  if ($LASTEXITCODE) { throw 'Binding failed' }
} catch {
  Write-Error 'Could not load saved billing sandbox credentials.'
  exit 1
}
