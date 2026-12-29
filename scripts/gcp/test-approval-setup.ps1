# Exercise the operator script with a synthetic command and no network.
$ErrorActionPreference = 'Stop'
$original = $env:CLOUDSDK_CONFIG
$scratch = New-TemporaryFile
$fake = "$scratch.ps1"
try {
    $env:CLOUDSDK_CONFIG = "$HOME/.config/gcloud-identity/approval-" + ('1' * 32)
    $state = @{ enabled=$false; reader=$null; writes=0; blocked=$false }
    @'
$global:LASTEXITCODE = 0
$command = $args -join ' '
$project = 'arcforge-runner-2059'
$result = switch -Wildcard ($command) {
    'config list *' { @{core=@{account='identity@arcforge.au'}}; break }
    'projects describe *' { @{projectId=$project;projectNumber='123456789';parent=@{type='organization';id='162490701549'};lifecycleState='ACTIVE'}; break }
    'billing projects describe *' { @{billingEnabled=$true}; break }
    '* describe gcp.resourceLocations *' { @{listPolicy=@{allowedValues=@('in:australia-southeast1-locations')}}; break }
    'resource-manager org-policies describe *' { @{booleanPolicy=@{enforced=!$state.blocked}}; break }
    'services list *' {
        @{config=@{name='run.googleapis.com'}}
        if ($state.enabled) { @{config=@{name='admin.googleapis.com'}}; @{config=@{name='firestore.googleapis.com'}} }
        break
    }
    'services enable admin.googleapis.com firestore.googleapis.com *' { $state.enabled=$true; $state.writes++; break }
    'iam service-accounts list *' { @{email='existing@example.invalid'}; if ($state.reader) { $state.reader }; break }
    'iam service-accounts create deploy-review-reader *' {
        $state.reader=@{email="deploy-review-reader@$project.iam.gserviceaccount.com";projectId=$project;
            uniqueId='123456789012345';displayName='Platform 3000 Workspace membership reader'}
        $state.writes++; $state.reader; break
    }
    'iam service-accounts disable deploy-review-reader@*' { $state.reader.disabled=$true; $state.writes++; break }
    'iam service-accounts get-iam-policy *' { @{}; break }
    'iam service-accounts keys list *' { break }
    default { throw "Unexpected command $command" }
}
if ($null -ne $result) { ConvertTo-Json -InputObject $result -Compress -Depth 8 }
'@ | Set-Content -LiteralPath $fake
    function Get-FileHash { @{Hash='A59F290CA5A8BCF425941F3D71E7F589EBDF971EC3858B70F33D95EA9BBA84A5'} }
    $scriptPath = Join-Path $PSScriptRoot 'approval-setup.ps1'
    & $scriptPath -GoogleCli $fake
    if ($state.writes) { throw 'Inspect wrote' }
    $state.blocked=$true
    try { & $scriptPath -GoogleCli $fake -Mode Prepare; throw 'Protection ignored' }
    catch { if ($_.Exception.Message -ne 'Missing key protection') { throw } }
    $state.blocked=$false
    & $scriptPath -GoogleCli $fake -Mode Prepare
    if ($state.writes -ne 2) { throw 'Unexpected writes' }
    try { & $scriptPath -GoogleCli $fake -Mode Prepare; throw 'Reader adopted' }
    catch { if ($_.Exception.Message -ne 'Existing reader requires its recorded ID') { throw } }
    & $scriptPath -GoogleCli $fake -Mode Prepare -ReaderId $state.reader.uniqueId
    & $scriptPath -GoogleCli $fake -Mode DisableReader -ReaderId $state.reader.uniqueId
    if ($state.writes -ne 3 -or !$state.reader.disabled) { throw 'Unexpected rollback' }
} finally {
    $env:CLOUDSDK_CONFIG = $original
    Remove-Item -LiteralPath $scratch.FullName,$fake -ErrorAction SilentlyContinue
}
