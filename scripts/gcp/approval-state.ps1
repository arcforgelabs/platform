# #3000. Private infrastructure only. No workload IAM, public ingress or approval.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$GoogleCli,
      [ValidateSet('Inspect','Create','DisableUnusedVersion')][string]$Mode='Inspect',
      [string]$Fingerprint)
$ErrorActionPreference = 'Stop'
$project = 'arcforge-runner-2059'
$region = 'australia-southeast1'
$store = 'deployment-approval'
$ring = "projects/$project/locations/$region/keyRings/$store"
$key = "$ring/cryptoKeys/receipts"
$version = "$key/cryptoKeyVersions/1"
function Assert-StateMatch($Ok, $Reason) { if (!$Ok) { throw $Reason } }
function Invoke-StateCommand {
    $lines = & $GoogleCli @args "--project=$project" --quiet --format=json 2>&1
    if ($LASTEXITCODE) { throw "Inspect before resuming: $($args[0]) $($args[1]) $($args[2])" }
    $data = ($lines | Where-Object { $_ -is [string] }) -join "`n"
    if ($data) { ConvertFrom-Json -InputObject $data -Depth 64 }
}
function Read-StateVersion {
    Invoke-StateCommand kms keys versions describe 1 --key=receipts "--location=$region" "--keyring=$store"
}
function Read-StatePublic {
    $pem = & $GoogleCli kms keys versions get-public-key 1 --key=receipts "--location=$region" "--keyring=$store" "--project=$project" --quiet 2>$null
    Assert-StateMatch (!$LASTEXITCODE -and $pem[0] -ceq '-----BEGIN PUBLIC KEY-----' -and
        $pem[-1] -ceq '-----END PUBLIC KEY-----') 'Public key unavailable'
    $der = [Convert]::FromBase64String(($pem[1..($pem.Count-2)] -join ''))
    Assert-StateMatch ($der.Length -eq 44 -and [Convert]::ToHexString($der[0..11]) -ceq '302A300506032B6570032100') 'Expected Ed25519 public key'
    $raw = [byte[]]$der[12..43]
    [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($raw)).ToLowerInvariant()
}
$check = @(& "$PSScriptRoot/approval-setup.ps1" -GoogleCli $GoogleCli -Mode Inspect)
Assert-StateMatch ($check -ccontains "Proposed origin https://deploy-review-961825154038.$region.run.app" -and
    $check -ccontains 'Missing APIs 0') 'Check project'
foreach ($name in 'deploy-approval-owner','deploy-review') {
    $service = Invoke-StateCommand run services describe $name "--region=$region"
    $iam = Invoke-StateCommand run services get-iam-policy $name "--region=$region"
    $template = $service.spec.template.spec
    Assert-StateMatch ($service.status.latestReadyRevisionName -and
        $service.status.latestCreatedRevisionName -ceq $service.status.latestReadyRevisionName -and
        $template.serviceAccountName -ceq "$name@$project.iam.gserviceaccount.com" -and
        ($template.containers[0].env | Where-Object name -CEQ ACTIVATION).value -ceq 'held' -and
        $service.metadata.annotations.'run.googleapis.com/invoker-iam-disabled' -ne 'true' -and
        $iam -and !$iam.bindings) 'Keep the installed services held'
}
$dbName = "projects/$project/databases/$store"
$databases = @(Invoke-StateCommand firestore databases list)
$rings = @(Invoke-StateCommand kms keyrings list "--location=$region")
$hasDb = $dbName -cin $databases.name
$hasRing = $ring -cin $rings.name
Write-Output "Prior database=$hasDb ring=$hasRing"
if ($Mode -eq 'Create') {
    Assert-StateMatch (!$hasDb -and !$hasRing) 'Existing state. Reconcile without retry.'
    $null = Invoke-StateCommand firestore databases create "--database=$store" "--location=$region" --type=firestore-native --edition=standard --delete-protection
    $hasDb = $true
}
if ($hasDb) {
    $db = Invoke-StateCommand firestore databases describe "--database=$store"
    Assert-StateMatch ($db.name -ceq $dbName -and $db.locationId -ceq $region -and
        $db.type -ceq 'FIRESTORE_NATIVE' -and $db.deleteProtectionState -ceq 'DELETE_PROTECTION_ENABLED') 'Check database state'
    Write-Output 'Verified Sydney native database with deletion protection'
}
if ($Mode -eq 'Create') {
    $null = Invoke-StateCommand kms keyrings create $store "--location=$region"
    Write-Output 'Created separate Sydney key ring'
    $null = Invoke-StateCommand kms keys create receipts "--keyring=$store" "--location=$region" --purpose=asymmetric-signing --default-algorithm=ec-sign-ed25519 --protection-level=software
    $hasRing = $true
}
if (!$hasRing) {
    Assert-StateMatch ($Mode -eq 'Inspect') 'No signing key found'
    return
}
$metadata = Invoke-StateCommand kms keys describe receipts "--keyring=$store" "--location=$region"
$policy = Invoke-StateCommand kms keys get-iam-policy receipts "--keyring=$store" "--location=$region"
Assert-StateMatch ($metadata.name -ceq $key -and $metadata.purpose -ceq 'ASYMMETRIC_SIGN' -and
    $policy -and !$policy.bindings) 'Check key identity or grants'
$v = Read-StateVersion
Assert-StateMatch ($v.name -ceq $version -and $v.algorithm -ceq 'EC_SIGN_ED25519' -and
    $v.protectionLevel -ceq 'SOFTWARE') 'Review signing version'
Write-Output "Version one $($v.state) created $($v.createTime)"
if ($v.state -ceq 'DISABLED' -and $Mode -eq 'Inspect') { return }
Assert-StateMatch ($v.state -ceq 'ENABLED') 'Not ready. Inspect before granting any access.'
$actual = Read-StatePublic
Write-Output "Public key SHA256 $actual"
if ($Mode -eq 'DisableUnusedVersion') {
    Assert-StateMatch ($Fingerprint -ceq $actual) 'Check recorded fingerprint'
    $null = Invoke-StateCommand kms keys versions disable 1 --key=receipts "--keyring=$store" "--location=$region"
    $after = Read-StateVersion
    Assert-StateMatch ($after.name -ceq $version -and $after.state -ceq 'DISABLED') 'Verify disabled state'
    Write-Output 'Unused version disabled'
}
