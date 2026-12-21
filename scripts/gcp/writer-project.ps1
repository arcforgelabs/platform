# #2059. From reviewed main on the identity workstation. No key downloads.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$GoogleCli, [switch]$Create, [switch]$ResumeSydney)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$project = 'arcforge-runner-2059'
# Use the existing reviewed Staff owner without copying the address.
$owners = @(Get-Content -LiteralPath "$PSScriptRoot/staff-keycloak-project" | Where-Object { $_ -cmatch '^OWNER=' })
if ($owners.Count -ne 1 -or $owners[0] -cnotmatch '^OWNER="(identity@[^"\s]+)"$') { throw 'Check Staff owner' }
$owner = $Matches[1]
if ($owner.Split('@').Count -ne 2 -or $owner.Split('@')[1] -cne 'arcforge.au') { throw 'Check Staff domain' }
$org = '162490701549'
$lanes = 'requester','verifier','publisher','cleanup','inspector'
$region = 'australia-southeast1'
$ring = 'writer-2059'
$algorithm = 'rsa-sign-pkcs1-3072-sha256'
if ($env:CLOUDSDK_CONFIG -ne "$HOME/.config/gcloud-identity" -or
    !(Test-Path -LiteralPath $GoogleCli -PathType Leaf) -or
    ![IO.Path]::IsPathFullyQualified($GoogleCli)) { throw 'Use the dedicated identity profile and absolute CLI path.' }
foreach ($item in Get-ChildItem Env:) {
    if ($item.Name -match '^CLOUDSDK_(AUTH_|API_ENDPOINT_OVERRIDES_|CORE_ACCOUNT|ACTIVE_CONFIG_NAME)' ) {
        throw 'Unexpected Google override'
    }
}
function Invoke-CloudCommand {
    $identity = @()
    if ($args[0] -notin 'config','auth') { $identity = @("--account=$owner") }
    $accountLookup = ($args.Count -eq 5 -and ($args[0..2] -join ' ') -ceq 'iam service-accounts describe')
    for ($attempt = 0; $attempt -le 12; $attempt++) {
        $result = & $GoogleCli @args @identity --quiet --format=json 2>&1
        if ($LASTEXITCODE -eq 0) { break }
        if (!$accountLookup -or $attempt -eq 12 -or ($result -join ' ') -cnotmatch '\bNOT_FOUND\b') {
            throw 'Google command failed. Check the current stage before any further action.'
        }
        Start-Sleep -Seconds 5
    }
    $result = @($result | Where-Object { $_ -is [string] })
    if ($result) { ($result -join "`n") | ConvertFrom-Json }
}
$active = @(Invoke-CloudCommand auth list '--filter=status:ACTIVE')
if ($active.Count -ne 1 -or $active[0].account -cne $owner) { throw 'Check the signed-in account.' }
$config = Invoke-CloudCommand config list
if ($config.PSObject.Properties.Name -contains 'auth' -or
    $config.PSObject.Properties.Name -contains 'api_endpoint_overrides') { throw 'Unexpected Google authentication settings' }
$orgInfo = Invoke-CloudCommand organizations describe $org
if ($orgInfo.name -cne "organizations/$org" -or $orgInfo.displayName -cne 'arcforge.au') { throw 'Unexpected organization' }
$billing = @(Invoke-CloudCommand billing accounts list '--filter=open=true')
if ($billing.Count -ne 1 -or $billing[0].name -cnotmatch '^billingAccounts/([0-9A-F]{6}-[0-9A-F]{6}-[0-9A-F]{6})$') {
    throw 'Expected one open billing account'
}
$id = $Matches[1]
function Assert-BillingOwner {
    $staff = Invoke-CloudCommand projects describe arcforge-staff-keycloak
    $current = Invoke-CloudCommand billing projects describe arcforge-staff-keycloak
    if ($staff.parent.type -cne 'organization' -or $staff.parent.id -ne $org -or
        !$current.billingEnabled -or $current.billingAccountName -cne "billingAccounts/$id") {
        throw 'Expected the Staff billing account under arcforge.au'
    }
}
Assert-BillingOwner
Write-Host "Staff billing account ending in $($id.Substring($id.Length - 4))"
if ($Create -and $ResumeSydney) { throw 'Choose exactly one operation' }
if ($ResumeSydney) {
    Write-Host 'Continue only for arcforge-runner-2059. Five Sydney keys on Staff billing, about US$0.30 monthly plus usage and tax.'
    if ((Read-Host 'Type the existing project name to continue') -cne $project) { throw 'Stopped before billing' }
}
if (!$ResumeSydney) {
    if (@(Invoke-CloudCommand projects list "--filter=projectId=$project").Count) {
        throw 'Project exists. Stop and reconcile. Never adopt an existing project.'
    }
    Write-Host "$project under arcforge.au. Link one billing account. Five Sydney software signing keys and five dedicated identities."
    Write-Host 'No runtime, network, recovery access, organization role changes or private key downloads.'
    if (!$Create) { return }
    if ((Read-Host 'Type the project name to create this exact set') -cne $project) { throw 'Stopped before creation' }
    Write-Host 'Creating empty project'
    $null = Invoke-CloudCommand projects create $project --no-enable-cloud-apis "--organization=$org" '--name=Arc Forge Writer' '--labels=env=prod,role=writer,owner=platform'
}
$record = Invoke-CloudCommand projects describe $project
if ($record.projectId -cne $project -or $record.parent.type -cne 'organization' -or
    $record.parent.id -ne $org -or $record.lifecycleState -cne 'ACTIVE') { throw 'Unexpected project' }
if ($ResumeSydney) {
    # Only the project created in the recorded #2059 window before billing.
    $created = [datetimeoffset]$record.createTime
    if ($created -lt [datetimeoffset]'2026-12-21T05:16:11Z' -or $created -gt [datetimeoffset]'2026-12-21T05:17:55Z' -or
        $record.name -cne 'Arc Forge Writer' -or $record.labels.env -cne 'prod' -or
        $record.labels.owner -cne 'platform' -or $record.labels.role -cne 'writer') { throw 'Unexpected project origin' }
    Write-Host 'Resuming original project. No project creation or policy changes.'
} else {
    Write-Host 'Setting project protections'
    foreach ($rule in 'iam.disableServiceAccountKeyCreation','iam.disableServiceAccountKeyUpload','compute.skipDefaultNetworkCreation') {
        $null = Invoke-CloudCommand resource-manager org-policies enable-enforce $rule "--project=$project"
    }
    $null = Invoke-CloudCommand resource-manager org-policies allow gcp.resourceLocations in:australia-southeast1-locations "--project=$project"
}
foreach ($rule in 'iam.disableServiceAccountKeyCreation','iam.disableServiceAccountKeyUpload','compute.skipDefaultNetworkCreation') {
    $effective = Invoke-CloudCommand resource-manager org-policies describe $rule "--project=$project" --effective
    if ($effective.booleanPolicy.enforced -isnot [bool] -or !$effective.booleanPolicy.enforced) { throw 'Protection absent' }
}
# The effective policy can expand the configured Sydney group to its region and zones.
$group = 'in:australia-southeast1-locations'
$policy = (Invoke-CloudCommand resource-manager org-policies describe gcp.resourceLocations "--project=$project").listPolicy
if (@($policy.allowedValues).Count -ne 1 -or $policy.allowedValues[0] -cne $group) { throw 'Unexpected configured location' }
$locations = (Invoke-CloudCommand resource-manager org-policies describe gcp.resourceLocations "--project=$project" --effective).listPolicy
$values = @($locations.allowedValues)
$expanded = @($region, "$region-a", "$region-b", "$region-c")
# The effective policy may also list the Sydney group without its in: prefix.
$expandedWithGroup = $expanded + "$region-locations"
if (!($values.Count -eq 1 -and $values[0] -ceq $group) -and
    !($values.Count -eq 4 -and !(Compare-Object -CaseSensitive $expanded $values)) -and
    !($values.Count -eq 5 -and !(Compare-Object -CaseSensitive $expandedWithGroup $values))) {
    throw 'Unexpected effective location policy'
}
Assert-BillingOwner
if ($ResumeSydney) {
    $prior = Invoke-CloudCommand billing projects describe $project
    if ($prior.projectId -cne $project -or $prior.billingEnabled -isnot [bool] -or $prior.billingEnabled -or
        ($prior.PSObject.Properties.Name -contains 'billingAccountName' -and $prior.billingAccountName)) {
        throw 'Expected original unbilled project'
    }
}
Write-Host 'Linking billing and enabling IAM and KMS'
$null = Invoke-CloudCommand billing projects link $project "--billing-account=$id"
$link = Invoke-CloudCommand billing projects describe $project
if (!$link.billingEnabled -or $link.billingAccountName -cne $billing[0].name) { throw 'Unexpected billing link' }
$null = Invoke-CloudCommand services enable iam.googleapis.com cloudkms.googleapis.com "--project=$project"
$location = @("--project=$project","--location=$region")
$null = Invoke-CloudCommand kms keyrings create $ring @location
$keys = @("--keyring=$ring") + $location
foreach ($lane in $lanes) {
    Write-Host "Creating isolated $lane identity and key"
    $name = "writer-$lane"
    $account = "$name@$project.iam.gserviceaccount.com"
    $null = Invoke-CloudCommand iam service-accounts create $name "--project=$project"
    $sa = Invoke-CloudCommand iam service-accounts describe $account "--project=$project"
    if ($sa.email -cne $account -or $sa.projectId -cne $project -or
        ($sa.PSObject.Properties.Name -contains 'disabled' -and $sa.disabled)) { throw 'Unexpected service account' }
    $null = Invoke-CloudCommand kms keys create $lane @keys --purpose=asymmetric-signing --protection-level=software "--default-algorithm=$algorithm"
    $expected = "projects/$project/locations/$region/keyRings/$ring/cryptoKeys/$lane/cryptoKeyVersions/1"
    for ($poll = 0; $poll -le 30; $poll++) {
        $version = Invoke-CloudCommand kms keys versions describe 1 "--key=$lane" @keys
        if ($version.name -cne $expected -or $version.algorithm -cne 'RSA_SIGN_PKCS1_3072_SHA256' -or
            $version.protectionLevel -cne 'SOFTWARE') { throw 'Unexpected signing version' }
        if ($version.state -ceq 'ENABLED') { break }
        if ($version.state -cne 'PENDING_GENERATION' -or $poll -eq 30) { throw 'Signing version unavailable' }
        Start-Sleep -Seconds 2
    }
    $before = Invoke-CloudCommand kms keys get-iam-policy $lane @keys
    if ($before.PSObject.Properties.Name -contains 'bindings' -and @($before.bindings).Count) {
        throw 'Unexpected existing grant'
    }
    $null = Invoke-CloudCommand kms keys add-iam-policy-binding $lane @keys "--member=serviceAccount:$account" --role=roles/cloudkms.signer
    $policy = Invoke-CloudCommand kms keys get-iam-policy $lane @keys
    $binding = @($policy.bindings)
    if ($binding.Count -ne 1 -or $binding[0].PSObject.Properties.Name -contains 'condition' -or $binding[0].role -cne 'roles/cloudkms.signer' -or
        @($binding[0].members).Count -ne 1 -or $binding[0].members[0] -cne "serviceAccount:$account") {
        throw 'Unexpected key policy'
    }
}
Write-Host 'Five direct key policies checked. Keep runtime disabled pending effective access review.'
