# Platform #3000. Run from the reviewed cut in an attended, isolated identity profile.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$GoogleCli,
    [ValidateSet('Inspect','Prepare','DisableReader')][string]$Mode = 'Inspect',
    [string]$ReaderId
)
$ErrorActionPreference = 'Stop'
$project = 'arcforge-runner-2059'
$region = 'australia-southeast1'
$name = 'deploy-review-reader'
$email = "$name@$project.iam.gserviceaccount.com"
$owners = @(Get-Content -LiteralPath "$PSScriptRoot/staff-keycloak-project" | Where-Object { $_ -cmatch '^OWNER=' })
if ($owners.Count -ne 1 -or $owners[0] -cnotmatch '^OWNER="(identity@[^"\s@]+)"$') { throw 'Check Staff owner' }
$owner = $Matches[1]
if ($owner.Split('@')[1] -cne 'arcforge.au') { throw 'Check Staff domain' }
$title = 'Platform 3000 Workspace membership reader'
if ($env:CLOUDSDK_CONFIG -cnotmatch ('^' + [regex]::Escape("$HOME/.config/gcloud-identity/approval-") + '[a-f0-9]{32}$') -or
    ![IO.Path]::IsPathFullyQualified($GoogleCli) -or
    (Get-FileHash -LiteralPath $GoogleCli).Hash -cne 'A59F290CA5A8BCF425941F3D71E7F589EBDF971EC3858B70F33D95EA9BBA84A5') {
    throw 'Use the attended approval profile and reviewed Google CLI'
}
if (Get-ChildItem Env: | Where-Object Name -Match '^CLOUDSDK_(AUTH_|API_ENDPOINT_OVERRIDES_|CORE_ACCOUNT|ACTIVE_CONFIG_NAME)') {
    throw 'Unexpected CLI override'
}
function Invoke-ApprovalCloud {
    $values = & $GoogleCli @args --quiet --format=json 2>&1
    if ($LASTEXITCODE) { throw "Google operation incomplete: $($args[0]) $($args[1]). Inspect before resuming." }
    $json = ($values | Where-Object { $_ -is [string] }) -join "`n"
    if ($json) { ConvertFrom-Json -InputObject $json -Depth 64 }
}
$config = Invoke-ApprovalCloud config list
if ($config.core.account -cne $owner -or $config.auth -or $config.api_endpoint_overrides) { throw 'Unexpected identity profile' }
function Invoke-ApprovalProject {
    Invoke-ApprovalCloud @args "--account=$owner" "--project=$project"
}
$info = Invoke-ApprovalProject projects describe $project
if ($info.projectId -cne $project -or $info.parent.type -cne 'organization' -or
    $info.parent.id -ne '162490701549' -or $info.lifecycleState -cne 'ACTIVE' -or
    $info.projectNumber -notmatch '^[1-9][0-9]{5,18}$') { throw 'Unexpected project' }
function Get-ApprovalReader {
    $all = @(Invoke-ApprovalProject iam service-accounts list)
    if (!$all.Count) { throw 'Incomplete service account inventory' }
    $match = @($all | Where-Object email -CEQ $email)
    if (!$match.Count) { return }
    if ($match.Count -ne 1 -or $match[0].displayName -cne $title -or
        $match[0].projectId -cne $project -or $match[0].uniqueId -cnotmatch '^[0-9]{10,32}$') {
        throw 'Unexpected reader identity'
    }
    $match[0]
}
$reader = Get-ApprovalReader
if ($Mode -eq 'DisableReader') {
    if (!$reader -or $reader.uniqueId -cne $ReaderId) { throw 'Check the recorded reader ID' }
    if (!$reader.disabled) { $null = Invoke-ApprovalProject iam service-accounts disable $email }
    $after = Get-ApprovalReader
    if ($after.uniqueId -cne $ReaderId -or $after.disabled -ne $true) { throw 'Disable unverified' }
    Write-Output 'Reader disabled'
    return
}
if (!(Invoke-ApprovalProject billing projects describe $project).billingEnabled) { throw 'Billing inactive' }
foreach ($rule in 'iam.disableServiceAccountKeyCreation','iam.disableServiceAccountKeyUpload') {
    $policy = Invoke-ApprovalProject resource-manager org-policies describe $rule --effective
    if ($policy.booleanPolicy.enforced -ne $true) { throw 'Missing key protection' }
}
$locations = (Invoke-ApprovalProject resource-manager org-policies describe gcp.resourceLocations --effective).listPolicy
$allowed = @($locations.allowedValues)
if (!$allowed.Count -or $locations.allValues -eq 'ALLOW' -or
    @($allowed | Where-Object { $_ -cnotin @("in:$region-locations","$region-locations",$region,"$region-a","$region-b","$region-c") }).Count) {
    throw 'Expected Sydney placement policy'
}
function Get-ApprovalMissing {
    $enabled = (Invoke-ApprovalProject services list --enabled).config.name
    if ('run.googleapis.com' -notin $enabled) { throw 'Expected existing Cloud Run project' }
    'admin.googleapis.com','firestore.googleapis.com' | Where-Object { $_ -notin $enabled }
}
$missing = @(Get-ApprovalMissing)
if ($Mode -eq 'Prepare') {
    if ($reader -and ($reader.uniqueId -cne $ReaderId -or $reader.disabled)) { throw 'Existing reader requires its recorded ID' }
    if (!$reader -and $ReaderId) { throw 'Recorded reader missing' }
    if ($missing.Count) { $null = Invoke-ApprovalProject services enable @missing }
    if (@(Get-ApprovalMissing).Count) { throw 'API activation pending. Inspect only.' }
    if (!$reader) {
        $created = Invoke-ApprovalProject iam service-accounts create $name "--display-name=$title"
        $ReaderId = $created.uniqueId
        $reader = Get-ApprovalReader
    }
    if (!$reader -or $reader.uniqueId -cne $ReaderId -or $reader.disabled) { throw 'Reader creation unverified' }
}
if ($reader) {
    $keys = @(Invoke-ApprovalProject iam service-accounts keys list "--iam-account=$email" --managed-by=user)
    $policy = Invoke-ApprovalProject iam service-accounts get-iam-policy $email
    if ($keys.Count -or $policy.bindings) { throw 'Unexpected user keys or direct grants' }
    Write-Output "Reader ID $($reader.uniqueId) disabled=$([bool]$reader.disabled)"
}
Write-Output "Proposed origin https://deploy-review-$($info.projectNumber).$region.run.app"
Write-Output "Missing APIs $(@(Get-ApprovalMissing).Count)"
