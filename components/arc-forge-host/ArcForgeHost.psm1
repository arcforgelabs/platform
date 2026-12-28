#Requires -Version 7.4
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$catalogue = Join-Path $PSScriptRoot 'plans.json'
if (!(Test-Path -LiteralPath $catalogue)) { $catalogue = Join-Path $PSScriptRoot '../../ui/gateway-plans.json' }
$plans = Get-Content -Raw -LiteralPath $catalogue | ConvertFrom-Json -AsHashtable

function Get-ArcForgeStartupReserve($Machines, $ServiceAgeSeconds) {
    $reserved = 0L
    foreach ($vm in $Machines) {
        if ($vm.State -eq 'Running') { continue }
        if ($vm.AutomaticStartAction -eq 'Nothing' -and $vm.State -ne 'Starting') { continue }
        # An off VM set to resume only if previously running will stay off.
        # Preserve the budget for managed Gateways and uncertain transitions.
        if ($vm.State -eq 'Off' -and $vm.AutomaticStartAction -eq 'StartIfRunning' -and
            $vm.Name -notlike 'prod-gw-*' -and $null -ne $ServiceAgeSeconds -and
            $null -ne $vm.AutomaticStartDelay -and
            $ServiceAgeSeconds -gt (300L + $vm.AutomaticStartDelay) -and
            @($vm.OperationalStatus).Count -eq 1 -and $vm.OperationalStatus[0] -eq 'Ok') { continue }
        # Windows excludes assigned memory, including paused and starting VMs.
        $reserved += [Math]::Max(0L, [long]$vm.MemoryStartup - [long]$vm.MemoryAssigned)
    }
    $reserved
}

function Get-ArcForgeMemoryBalance($AvailableBytes, $StartupBytes) {
    # Keep the deficit so setup can show the full amount to free.
    [long]$AvailableBytes - [long]$StartupBytes
}

function Get-ArcForgeServiceAge([DateTimeOffset]$Start, [DateTimeOffset]$Now) {
    ($Now.UtcDateTime - $Start.UtcDateTime).TotalSeconds
}

function Get-ArcForgeMemorySnapshot($Age) {
    $before = @(Get-VM)
    foreach ($attempt in 1..3) {
        $os = Get-CimInstance Win32_OperatingSystem
        $after = @(Get-VM)
        $fields = 'Id','State','MemoryAssigned','MemoryStartup','AutomaticStartAction','AutomaticStartDelay','Name',{ $_.OperationalStatus -join ',' }
        if ($before.Count -eq $after.Count -and
            (!$before.Count -or !(Compare-Object $before $after -Property $fields))) {
            return @{ Reserve = Get-ArcForgeStartupReserve $after $Age; OS = $os }
        }
        $before = $after
    }
    throw 'VM memory is changing. Check again when startup finishes.'
}

function Get-ArcForgeCapacity {
    [CmdletBinding()]
    param([Parameter(Mandatory)][string]$VolumeRoot)
    $hostInfo = Get-VMHost
    $drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($VolumeRoot))
    if ($drive.DriveType -ne 'Fixed') { throw 'Choose a fixed local disk.' }
    # During VMMS startup even an Off VM can be waiting for its delayed start.
    # Keep its reserve through that delay and five minutes of startup time.
    $started = Get-CimInstance Win32_Process -Filter "Name='vmms.exe'" -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty CreationDate -First 1
    $age = if ($started) { Get-ArcForgeServiceAge $started ([DateTimeOffset]::UtcNow) }
    # Sample on either side of the Windows reading. Retry a changing VM
    # inventory rather than counting a boot allocation twice or missing it.
    $snapshot = Get-ArcForgeMemorySnapshot $age
    $reserved = $snapshot.Reserve
    $os = $snapshot.OS
    $balance = Get-ArcForgeMemoryBalance ([long]$os.FreePhysicalMemory * 1KB) $reserved
    [pscustomobject]@{
        MemoryBalance = $balance
        Processors = $hostInfo.LogicalProcessorCount
        StartupReserve = $reserved
        FreeMemory = [Math]::Max(0L, $balance)
        FreeDisk = $drive.AvailableFreeSpace
    }
}

function Resolve-ArcForgeMachine {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]$Machine,
        [Parameter(Mandatory)]$Enrollment,
        [Parameter(Mandatory)]$Capacity
    )
    foreach ($field in 'computer_id','operation_id') {
        if ($Machine.$field -isnot [string] -or $Machine.$field -cnotmatch '\A[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\z') {
            throw 'Invalid computer or operation.'
        }
    }
    if ($Machine.account_id -isnot [string] -or $Machine.account_id -cnotmatch '\Ac[0-9a-hjkmnp-tv-z]{5}\z' -or
        $Machine.box_id -isnot [string] -or $Machine.box_id -ceq 'b2ka0z' -or $Machine.box_id -cnotmatch '\Ab[0-9a-hjkmnp-tv-z]{5}\z' -or
        $Machine.account_id -cne $Enrollment.account_id -or $Machine.computer_id -cne $Enrollment.computer_id -or
        $Machine.generation -isnot [long] -or $Machine.generation -lt 1 -or $Machine.generation -ne $Enrollment.generation -or
        $Enrollment.enabled -isnot [bool] -or !$Enrollment.enabled) { throw 'Enrollment changed or revoked.' }
    $name = 'prod-gw-' + $Machine.box_id + '-01'
    if ($Machine.offer_id -isnot [string] -or $plans.Keys -cnotcontains $Machine.offer_id) { throw 'Unsupported Team size.' }
    $size = $plans[$Machine.offer_id]
    $expected = @{
        version = 1L; host = $name; build = 'team-cloud'; os = 'ubuntu-26.04-amd64'
        plan = $size.plan; cpu = $size.cpu; memoryGiB = $size.memoryGiB; systemGB = $size.systemGB; worktreesGB = 40L
    }
    foreach ($key in $expected.Keys) {
        if (!$expected[$key].Equals($Machine.$key)) { throw "Unexpected build field $key." }
    }
    $memory = $size.memoryGiB * 1GB
    $system = $size.systemGB * 1000000000L
    $work = 40000000000L
    if ($Enrollment.reserve_memory_bytes -lt 0 -or $Enrollment.reserve_disk_bytes -lt 0) { throw 'Invalid host reserve.' }
    if ($size.cpu -gt $Capacity.Processors -or
        $memory + $Enrollment.reserve_memory_bytes -gt $Capacity.FreeMemory -or
        $system + $work + $Enrollment.reserve_disk_bytes -gt $Capacity.FreeDisk) {
        throw 'Not enough space or memory after the computer reserve.'
    }
    [pscustomobject]@{
        Name = $name; ProcessorCount = $size.cpu; MemoryBytes = $memory
        SystemBytes = $system; WorkBytes = $work
        Operation = $Machine.operation_id
    }
}

# Private release boundary. The caller is the trusted host service, never the
# browser. Only the machine record comes from the provider. Media, enrollment
# and the per-guest network are pinned by the local administrator.
function New-ArcForgeMachine {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)][string]$MachineJson,
        [Parameter(Mandatory)][string]$HostRoot
    )
    $root = (Resolve-Path -LiteralPath $HostRoot).ProviderPath
    $machine = ConvertFrom-Json -InputObject $MachineJson
    $lock = [IO.File]::Open((Join-Path $root 'build.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
    try {
        $enrollment = Get-Content -LiteralPath (Join-Path $root 'enrollment.json') -Raw | ConvertFrom-Json
        $spec = Resolve-ArcForgeMachine $machine $enrollment (Get-ArcForgeCapacity $root)
        $dir = Join-Path $root $spec.Name
        $receipt = Join-Path $root ($spec.Operation + '.json')
        if ((Test-Path -LiteralPath $receipt) -or (Test-Path -LiteralPath $dir) -or
            (Get-VM | Where-Object Name -EQ $spec.Name)) { throw 'Already claimed. Inspect this operation before continuing.' }
        $bundle = Join-Path $root ('approved\' + $spec.Operation)
        $approvalPath = Join-Path $bundle 'approval.json'
        $approved = Get-Content -Raw -LiteralPath $approvalPath
        $approval = $approved | ConvertFrom-Json
        if ($approval.expires_at -isnot [datetime] -or $approval.expires_at.Kind -eq [DateTimeKind]::Unspecified) {
            throw 'Expected an approval deadline with a time zone.'
        }
        $deadline = [DateTimeOffset]::new($approval.expires_at)
        $image = Join-Path $root 'ubuntu-26.04-amd64.vhdx'
        $seed = Join-Path $bundle 'cidata.iso'
        if ($approval.machine_sha256 -cne [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($MachineJson))) -or
            $approval.seed_sha256 -cne (Get-FileHash -LiteralPath $seed).Hash -or
            $enrollment.image_sha256 -cne (Get-FileHash -LiteralPath $image).Hash -or
            $deadline -le [DateTimeOffset]::UtcNow) { throw 'Expired approval or changed media.' }
        $base = Get-VHD -Path $image
        if ($base.ParentPath -or $base.Attached -or $base.Size -gt $spec.SystemBytes) { throw 'Expected a standalone Ubuntu disk.' }
        $switch = Get-VMSwitch -Id ([guid]$approval.switch_id)
        if ($switch.SwitchType -ne 'Internal' -or $switch.Name -cne ('ArcForge-' + $machine.box_id) -or
            (Get-VM | Get-VMNetworkAdapter | Where-Object SwitchId -EQ $switch.Id)) { throw 'A dedicated outbound network is required.' }
        # This marker survives any interrupted allocation. Reconciliation is
        # read-only. Never erase, reformat or start a disk found by name.
        $claim = [IO.File]::Open($receipt, 'CreateNew', 'Write', 'None')
        try {
            $claim.Write([Text.Encoding]::UTF8.GetBytes($MachineJson))
            $claim.Flush($true)
        } finally { $claim.Dispose() }
        $null = New-Item -ItemType Directory -Path $dir
        $system = Join-Path $dir 'system.vhdx'
        $work = Join-Path $dir 'worktrees.vhdx'
        Convert-VHD -Path $image -DestinationPath $system -VHDType Fixed
        if ($base.Size -lt $spec.SystemBytes) { Resize-VHD -Path $system -SizeBytes $spec.SystemBytes }
        $null = New-VHD -Path $work -SizeBytes $spec.WorkBytes -Fixed
        $vm = New-VM -Name $spec.Name -Generation 2 -Path $dir -MemoryStartupBytes $spec.MemoryBytes -VHDPath $system -SwitchName $switch.Name
        Set-VM -VM $vm -StaticMemory -ProcessorCount $spec.ProcessorCount -AutomaticStartAction Nothing -AutomaticStopAction ShutDown -CheckpointType Disabled -AutomaticCheckpointsEnabled $false -Notes $spec.Operation
        Set-VMFirmware -VM $vm -EnableSecureBoot On -SecureBootTemplate MicrosoftUEFICertificateAuthority
        Set-VMNetworkAdapter -VM $vm -MacAddressSpoofing Off -DhcpGuard On -RouterGuard On
        Add-VMHardDiskDrive -VM $vm -Path $work
        Add-VMDvdDrive -VM $vm -Path $seed
        $actual = Get-VM -Id $vm.Id
        $disks = @(Get-VMHardDiskDrive -VM $actual)
        if ($actual.MemoryStartup -ne $spec.MemoryBytes -or $actual.ProcessorCount -ne $spec.ProcessorCount -or
            $disks.Count -ne 2 -or $disks.Path -notcontains $system -or $disks.Path -notcontains $work -or
            (Get-VHD -Path $system).Size -ne $spec.SystemBytes -or (Get-VHD -Path $work).Size -ne $spec.WorkBytes) {
            throw 'Machine readback failed. Inspect the stopped machine.'
        }
        $current = Get-Content -Raw -LiteralPath (Join-Path $root 'enrollment.json') | ConvertFrom-Json
        if ($current.enabled -isnot [bool] -or !$current.enabled -or $current.generation -ne $machine.generation -or
            $current.computer_id -cne $machine.computer_id -or $current.account_id -cne $machine.account_id -or
            (Get-Content -Raw -LiteralPath $approvalPath) -cne $approved -or
            (Get-FileHash -LiteralPath $seed).Hash -cne $approval.seed_sha256 -or
            $current.image_sha256 -cne $enrollment.image_sha256 -or
            $deadline -le [DateTimeOffset]::UtcNow) { throw 'Approval changed. Leave the machine stopped.' }
        Start-VM -VM $actual
        $running = Get-VM -Id $vm.Id
        if ($running.State -ne 'Running') { throw 'Inspect boot status before continuing.' }
        Set-VM -VM $running -AutomaticStartAction StartIfRunning
        [pscustomobject]@{ Operation = $spec.Operation; VmId = $vm.Id; State = 'configuring' }
    } finally { $lock.Dispose() }
}
Export-ModuleMember -Function Get-ArcForgeCapacity,Resolve-ArcForgeMachine,New-ArcForgeMachine
