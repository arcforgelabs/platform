# #3000. Private, held revisions only. This step cannot activate approval.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$GoogleCli, [Parameter(Mandatory)][string]$Crane,
      [Parameter(Mandatory)][string]$Archive, [Parameter(Mandatory)][string]$Commit,
      [Parameter(Mandatory)][string]$ArchiveHash, [switch]$Install)
$ErrorActionPreference = 'Stop'
$project = 'arcforge-runner-2059'
$number = '961825154038'
$region = 'australia-southeast1'
$origin = "https://deploy-review-$number.$region.run.app"
$repository = 'deployment-approval'
$registry = "$region-docker.pkg.dev"
$path = "$registry/$project/$repository/approval"
$accounts = [ordered]@{'deploy-approval-owner'='owner'; 'deploy-review'='browser'}
function Assert-Stage($Ok, $Reason) { if (!$Ok) { throw $Reason } }
Assert-Stage ($Commit -cmatch '^[0-9a-f]{40}$' -and $Commit -ceq (git -C $PSScriptRoot rev-parse HEAD) -and
    !(git -C $PSScriptRoot status --porcelain)) 'Use clean reviewed main'
Assert-Stage ([IO.Path]::IsPathFullyQualified($Crane) -and
    (Get-FileHash -LiteralPath $Crane).Hash -ceq 'E22E47202CECE45D09FE92919BDB683F56F548D360CB96F6A852DEFD965C935D') 'Check crane 0.22.1'
Assert-Stage ([IO.Path]::IsPathFullyQualified($Archive) -and $ArchiveHash -cmatch '^[A-F0-9]{64}$' -and
    (Get-FileHash -LiteralPath $Archive).Hash -ceq $ArchiveHash) 'Archive mismatch'
$archiveDigest = & $Crane digest --tarball $Archive
Assert-Stage (!$LASTEXITCODE -and $archiveDigest -cmatch '^sha256:[a-f0-9]{64}$') 'Check image archive'
# Run the same project, location, profile, API and owner checks as the reader setup.
$check = @(& "$PSScriptRoot/../gcp/approval-setup.ps1" -GoogleCli $GoogleCli -Mode Inspect)
Assert-Stage ($check -ccontains "Proposed origin $origin" -and $check -ccontains 'Missing APIs 0' -and
    ($check -cmatch '^Reader ID [0-9]+ disabled=False$')) 'Reader unavailable'
$owner = Get-Content "$PSScriptRoot/../gcp/staff-keycloak-project" | Where-Object { $_ -cmatch '^OWNER=' }
$group = 'deployment-approvers@' + $owner.Split('@')[1].Trim('"')
function Invoke-StageCloud {
    $raw = & $GoogleCli @args "--project=$project" --quiet --format=json 2>&1
    if ($LASTEXITCODE) { throw "Check stage $($args[0]) $($args[1]) $($args[2]) before resuming" }
    $json = ($raw | Where-Object {$_ -is [string]}) -join "`n"
    if ($json) { ConvertFrom-Json -InputObject $json -Depth 80 }
}
$existing = @(Invoke-StageCloud run services list "--region=$region")
$all = @(Invoke-StageCloud iam service-accounts list)
$repos = @(Invoke-StageCloud artifacts repositories list "--location=$region")
Assert-Stage ($all.Count -gt 0) 'Missing inventory'
foreach ($name in $accounts.Keys) {
    $email = "$name@$project.iam.gserviceaccount.com"
    $service = @($existing | Where-Object { $_.metadata.name -eq $name })
    $account = @($all | Where-Object email -EQ $email)
    Write-Output "$name services=$($service.Count) identities=$($account.Count)"
    if ($Install) { Assert-Stage (!$service.Count -and !$account.Count) 'Name in use. Reconcile before continuing.' }
}
$found = @($repos | Where-Object name -Like "*/repositories/$repository")
Write-Output "Repository count $($found.Count) reviewed image $archiveDigest"
if (!$Install) { return }
Assert-Stage (!$found.Count) 'Repository in use. Inspect existing resources.'
$null = Invoke-StageCloud artifacts repositories create $repository "--location=$region" --repository-format=docker --immutable-tags
$repo = Invoke-StageCloud artifacts repositories describe $repository "--location=$region"
Assert-Stage ($repo.format -ceq 'DOCKER' -and $repo.dockerConfig.immutableTags -eq $true) 'Repository not verified'
Write-Output 'Created private immutable repository'
$prev = $env:DOCKER_CONFIG
$priorPath = $env:PATH
try {
    $env:DOCKER_CONFIG = Join-Path $env:CLOUDSDK_CONFIG 'registry'
    $null = New-Item -Type Directory -Path $env:DOCKER_CONFIG
    $env:PATH = (Split-Path -Parent $GoogleCli) + ';' + $priorPath
    $helper = (Get-Command docker-credential-gcloud.cmd).Source
    Assert-Stage ((Split-Path $helper) -eq (Split-Path $GoogleCli)) 'Unexpected registry helper'
    @{credHelpers=@{$registry='gcloud'}} | ConvertTo-Json | Set-Content (Join-Path $env:DOCKER_CONFIG config.json)
    & $Crane push $Archive "${path}:$Commit" *> $null
    Assert-Stage (!$LASTEXITCODE) 'Upload incomplete. Reconcile the immutable tag.'
    $remote = & $Crane digest "${path}:$Commit" 2>$null
    Assert-Stage (!$LASTEXITCODE -and $remote -ceq $archiveDigest) 'Remote image mismatch'
    Write-Output "Verified image $remote"
} finally {
    $env:DOCKER_CONFIG = $prev
    $env:PATH = $priorPath
}
foreach ($name in $accounts.Keys) {
    $role = $accounts[$name]
    $email = "$name@$project.iam.gserviceaccount.com"
    $identity = Invoke-StageCloud iam service-accounts create $name "--display-name=Platform 3000 $role"
    Assert-Stage ($identity.email -ceq $email -and $identity.uniqueId -cmatch '^[0-9]{10,32}$') 'Check identity'
    Write-Output "Created $role identity $($identity.uniqueId)"
    $verified = $false
    for ($attempt=0; $attempt -lt 12; $attempt++) {
        try {
            $read = Invoke-StageCloud iam service-accounts describe $email
            if ($read.uniqueId -ceq $identity.uniqueId -and !$read.disabled) { $verified = $true; break }
        } catch { }
        Start-Sleep -Seconds 5
    }
    Assert-Stage $verified 'Identity readback pending'
    $null = Invoke-StageCloud run deploy $name "--region=$region" "--service-account=$email" "--image=$path@$remote" `
        "--set-env-vars=REVIEW_ORIGIN=$origin,REVIEW_GROUP=$group,SERVICE_ROLE=$role,ACTIVATION=held" --port=8080 --min=0 --max=2 `
        --cpu=1 --memory=512Mi --cpu-throttling --no-allow-unauthenticated --invoker-iam-check --ingress=all
    $s = Invoke-StageCloud run services describe $name "--region=$region"
    $iam = Invoke-StageCloud run services get-iam-policy $name "--region=$region"
    $template = $s.spec.template.spec
    $container = $template.containers[0]
    Assert-Stage ($s.status.latestReadyRevisionName -and $s.status.latestReadyRevisionName -ceq $s.status.latestCreatedRevisionName -and
        $template.serviceAccountName -ceq $email -and $container.image -ceq "$path@$remote" -and
        ($container.env | Where-Object name -EQ ACTIVATION).value -ceq 'held' -and
        $s.metadata.annotations.'run.googleapis.com/invoker-iam-disabled' -ne 'true' -and
        $iam -and !$iam.bindings) 'Service drift. Keep held and reconcile.'
    Write-Output "Private held $name $($s.status.latestReadyRevisionName)"
}
