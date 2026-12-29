$ErrorActionPreference = 'Stop'
$scratch = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N')))
try {
    $script = Join-Path $scratch.FullName 'approval-state.ps1'
    $stub = Join-Path $scratch.FullName 'approval-setup.ps1'
    $cli = Join-Path $scratch.FullName 'fake.ps1'
    Copy-Item "$PSScriptRoot/approval-state.ps1" $script
    @'
param($GoogleCli,$Mode)
"Proposed origin https://deploy-review-961825154038.australia-southeast1.run.app"
"Missing APIs 0"
'@ | Set-Content $stub
    $state = @{db=$false;ring=$false;key=$false;disabled=$false;writes=0}
    @'
$global:LASTEXITCODE=0
$answer=switch -Wildcard ($args -join ' ') {
 'run services describe *' {
    @{status=@{latestReadyRevisionName='r';latestCreatedRevisionName='r'}
      spec=@{template=@{spec=@{serviceAccountName="$($args[3])@$project.iam.gserviceaccount.com"
        containers=@(@{env=@(@{name='ACTIVATION';value='held'})})}}}}
    break
 }
 '* get-iam-policy *' { @{etag='fixture'}; break }
 'firestore databases list *' { if($state.db){@{name=$dbName}}; break }
 'firestore databases create *' { $state.db=$true; $state.writes++; break }
 'firestore databases describe *' {
    @{name=$dbName; locationId=$region; type='FIRESTORE_NATIVE';deleteProtectionState='DELETE_PROTECTION_ENABLED'}
    break
 }
 'kms keyrings list *' { if($state.ring){@{name=$ring}}; break }
 'kms keyrings create *' { $state.ring=$true; $state.writes++; break }
 'kms keys create *' { $state.key=$true; $state.writes++; break }
 'kms keys describe *' { if($state.key){@{name=$key; purpose='ASYMMETRIC_SIGN'}}; break }
 'kms keys versions describe *' {
    @{name=$version;algorithm='EC_SIGN_ED25519';protectionLevel='SOFTWARE'
      state=$(if($state.disabled){'DISABLED'}else{'ENABLED'})};break
 }
 'kms keys versions get-public-key *' {
    '-----BEGIN PUBLIC KEY-----'
    [Convert]::ToBase64String([byte[]]([Convert]::FromHexString('302A300506032B6570032100') + (1..32)))
    '-----END PUBLIC KEY-----'
    return
 }
 'kms keys versions disable *' { $state.disabled=$true; $state.writes++; break }
 default { throw 'Unexpected command' }
}
if($args[3] -eq 'get-public-key'){ $answer } elseif ($answer){ $answer | ConvertTo-Json -Depth 12 }
'@ | Set-Content $cli
    & $script -GoogleCli $cli
    if($state.writes){throw 'Inspect wrote'}
    $created = & $script -GoogleCli $cli -Mode Create
    $pin = ($created -match '^Public key SHA256 ') -replace '^Public key SHA256 ',''
    if ($state.writes -ne 3 -or !$pin){throw 'Missing resources'}
    try { & $script -GoogleCli $cli -Mode Create; throw 'Duplicate create' }
    catch { if ($_.Exception.Message -notmatch '^Existing state'){throw} }
    try { & $script -GoogleCli $cli -Mode DisableUnusedVersion -Fingerprint bad; throw 'Bad pin accepted' }
    catch { if ($_.Exception.Message -ne 'Check recorded fingerprint'){throw} }
    & $script -GoogleCli $cli -Mode DisableUnusedVersion -Fingerprint $pin[0]
    if (!$state.disabled -or $state.writes -ne 4){throw 'Disable failed'}
} finally {
    Remove-Item -LiteralPath $script,$stub,$cli -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $scratch.FullName -ErrorAction SilentlyContinue
}
