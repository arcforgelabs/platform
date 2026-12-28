# Optional Windows sign-in bridge for an already enabled WSL systemd target.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidatePattern('\A[A-Za-z0-9][A-Za-z0-9_.-]*\z')]
    [string]$Distribution,
    [Parameter(Mandatory)][guid]$Enrollment
)
$ErrorActionPreference = 'Stop'
$target = "arcforge-local-$Enrollment.target"
$task = "Arc Forge - Local agent $Enrollment"
$wsl = "$env:SystemRoot\System32\wsl.exe"
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
if (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue) {
    throw 'This sign-in task already exists.'
}
& $wsl --distribution $Distribution --exec /usr/bin/systemctl is-enabled --quiet $target
if ($LASTEXITCODE -ne 0) { throw 'Enable the local agent target in WSL first.' }
& $wsl --distribution $Distribution --exec /usr/bin/systemctl --no-ask-password start $target
if ($LASTEXITCODE -ne 0) { throw 'The WSL user cannot start this service unattended.' }

# WSL may exit when the last foreground command ends. Release it on a
# deliberate stop, and never start a disabled or removed target at login.
$arguments = '--distribution {0} --exec /bin/sh -c "/usr/bin/systemctl is-enabled --quiet {1} || exit 0; exec /usr/bin/systemctl --no-ask-password --wait start {1}"' -f $Distribution, $target
$action = New-ScheduledTaskAction -Execute $wsl -Argument $arguments
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $task -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Keep the paired local agent available in WSL while its service is enabled.'
Start-ScheduledTask -TaskName $task
Start-Sleep -Seconds 2
if ((Get-ScheduledTask -TaskName $task).State -ne 'Running') {
    throw 'The task did not stay running. Check its last result in Task Scheduler.'
}
