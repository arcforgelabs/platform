#Requires -Version 7.4
$ErrorActionPreference = 'Stop'
$rehearsalBox = & "$PSScriptRoot/Get-RehearsalBox.ps1"
Set-StrictMode -Version Latest
Import-Module (Join-Path $PSScriptRoot 'ArcForgeHost.psm1') -Force
$repo = Resolve-Path (Join-Path $PSScriptRoot '../..')
$catalogue = Get-Content -Raw "$repo/catalogue/boxes.json" | ConvertFrom-Json -AsHashtable
$plans = Get-Content -Raw "$repo/ui/gateway-plans.json" | ConvertFrom-Json -AsHashtable
$variables = Get-Content -Raw "$repo/tofu/modules/team-cloud/variables.tf"
$default = [regex]::Match($variables,'(?s)variable "plan".*?default\s*=\s*"([^"]+)"').Groups[1].Value
$enrollment = @{
    account_id='c7k2mq'; computer_id='6c708600-eaca-4ab7-a5c8-c9154a657b57'
    generation=3; enabled=$true; reserve_memory_bytes=4GB; reserve_disk_bytes=10GB
}
$capacity = @{ Processors=8; FreeMemory=40GB; FreeDisk=512GB }
$names = @()
foreach ($key in $plans.Keys) {
    $size = $plans[$key]
    $plan = if ($key -eq 'team') { $default } else { $catalogue[$key].plan }
    if ($catalogue[$key].build -ne 'team-cloud' -or $plan -cne $size.plan -or
        $plan -cnotmatch '^vx1-[gm]-(\d+)c-(\d+)g-(\d+)s$' -or
        [int]$Matches[1] -ne $size.cpu -or [int]$Matches[2] -ne $size.memoryGiB -or
        [int]$Matches[3] -ne $size.systemGB) { throw "Vultr contract drift for $key" }
    $box = 'b7k2m' + $names.Count
    $request = @{
        version=1; build='team-cloud'; worktreesGB=40; offer_id=$key
        box_id=$box; host="prod-gw-$box-01"; os='ubuntu-26.04-amd64'
        account_id=$enrollment.account_id; computer_id=$enrollment.computer_id
        operation_id=[guid]::NewGuid().ToString(); generation=3
    }
    foreach ($field in $size.Keys) { $request[$field]=$size[$field] }
    $spec = Resolve-ArcForgeMachine ($request | ConvertTo-Json | ConvertFrom-Json) $enrollment $capacity
    if ($spec.Name -in $names -or $spec.MemoryBytes -ne $size.memoryGiB * 1GB -or
        $spec.ProcessorCount -ne $size.cpu -or $spec.WorkBytes -ne 40000000000L) { throw 'Invalid allocation.' }
    $names += $spec.Name
}
function Assert-Refused($change, $policy, $space) {
    $inputRecord = $request.Clone()
    foreach ($field in $change.Keys) { $inputRecord[$field] = $change[$field] }
    try {
        $null = Resolve-ArcForgeMachine ($inputRecord | ConvertTo-Json | ConvertFrom-Json) $policy $space
    } catch { return }
    throw 'Invalid allocation accepted.'
}
Assert-Refused @{ box_id=$rehearsalBox; host="prod-gw-$rehearsalBox-01" } $enrollment $capacity
Assert-Refused @{ generation=2 } $enrollment $capacity
Assert-Refused @{ account_id='c7k2mr' } $enrollment $capacity
Assert-Refused @{ box_id='../bad' } $enrollment $capacity
Assert-Refused @{ cpu=48 } $enrollment $capacity
Assert-Refused @{ worktreesGB=100 } $enrollment $capacity
Assert-Refused @{} $enrollment @{Processors=8;FreeMemory=2GB;FreeDisk=512GB}
Assert-Refused @{} $enrollment @{Processors=8;FreeMemory=64GB;FreeDisk=64GB}
$enrollment.enabled=$false
Assert-Refused @{} $enrollment $capacity
"PASS $($names.Count) Team sizes and nine refusal cases. No VM created."

$budget = & (Get-Module ArcForgeHost) {
    Get-ArcForgeStartupReserve @(
        @{Name='off'; State='Off'; AutomaticStartDelay=0; OperationalStatus=@('Ok'); AutomaticStartAction='StartIfRunning'; MemoryAssigned=0L; MemoryStartup=1GB}
        @{Name='prod-gw-b00001-01'; State='Off'; AutomaticStartAction='StartIfRunning'; MemoryAssigned=0L; MemoryStartup=2GB}
        @{Name='always'; State='Off'; AutomaticStartAction='Start'; MemoryAssigned=0L; MemoryStartup=4GB}
        @{Name='saved'; State='Saved'; AutomaticStartAction='StartIfRunning'; MemoryAssigned=0L; MemoryStartup=8GB}
        @{Name='live'; State='Running'; AutomaticStartAction='Start'; MemoryAssigned=0L; MemoryStartup=16GB}
        @{Name='manual'; State='Off'; AutomaticStartAction='Nothing'; MemoryAssigned=0L; MemoryStartup=32GB}
    ) 3600
}
if ($budget -ne 14GB) { throw "Unexpected startup reserve $budget" }
'PASS startup reserve for six VM states and policies.'
$balance = & (Get-Module ArcForgeHost) { Get-ArcForgeMemoryBalance 6GB 10GB }
if (12GB - $balance -ne 16GB) { throw 'Startup memory deficit was lost.' }
& (Get-Module ArcForgeHost) {
    $vm = @{Name='delayed'; State='Off'; AutomaticStartAction='StartIfRunning'; MemoryAssigned=0L; MemoryStartup=8GB;
            AutomaticStartDelay=600; OperationalStatus=@('Ok')}
    foreach ($age in $null, 0, 600, 900) {
        if ((Get-ArcForgeStartupReserve @($vm) $age) -ne 8GB) { throw 'Lost delayed startup reserve.' }
    }
    $vm.OperationalStatus = @('Starting')
    if ((Get-ArcForgeStartupReserve @($vm) 3600) -ne 8GB) { throw 'Lost transitioning VM reserve.' }
}
$elapsed = & (Get-Module ArcForgeHost) {
    Get-ArcForgeServiceAge '2026-10-04T01:59:00+09:30' '2026-10-04T03:01:00+10:30'
}
if ($elapsed -ne 120) { throw 'Local clock change affected the startup reserve.' }
& (Get-Module ArcForgeHost) {
    $starting = @{Name='manual'; State='Starting'; AutomaticStartAction='Nothing'; MemoryAssigned=0L; MemoryStartup=8GB}
    $reserve = Get-ArcForgeStartupReserve @($starting) 3600
    if ((Get-ArcForgeMemoryBalance 20GB $reserve) -ne 12GB) { throw 'Missing startup allocation.' }
    foreach ($assigned in 4GB,8GB) {
        $starting.MemoryAssigned = $assigned
        $reserve = Get-ArcForgeStartupReserve @($starting) 3600
        if ((Get-ArcForgeMemoryBalance (20GB - $assigned) $reserve) -ne 12GB) { throw 'Double-counted boot memory.' }
    }
    $starting.State = 'Paused'
    foreach ($action in 'Nothing','StartIfRunning') {
        $starting.AutomaticStartAction = $action
        if ((Get-ArcForgeStartupReserve @($starting) 3600) -ne 0L) { throw 'Double-counted paused VM.' }
    }
    $starting.State = 'Running'
    $reserve = Get-ArcForgeStartupReserve @($starting) 3600
    if ((Get-ArcForgeMemoryBalance 12GB $reserve) -ne 12GB) { throw 'Double-counted running VM.' }
}

& (Get-Module ArcForgeHost) {
    $reads = [Collections.Generic.Queue[long]]::new()
    foreach ($value in 0L,4GB,8GB,8GB) { $reads.Enqueue($value) }
    function Get-VM {
        [pscustomobject]@{ Name='transition'; Id='1'; OperationalStatus=@('Ok'); AutomaticStartAction='Nothing'; AutomaticStartDelay=0;
            State='Starting'; MemoryStartup=8GB; MemoryAssigned=$reads.Dequeue() }
    }
    function Get-CimInstance { @{ FreePhysicalMemory = 12GB / 1KB } }
    $sample = Get-ArcForgeMemorySnapshot 3600
    if ($sample.Reserve -ne 0 -or $reads.Count) { throw 'Did not retry the changing VM measurement.' }
}
