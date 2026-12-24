[CmdletBinding()]
param(
  [Parameter(Mandatory=$true)][string]$ProjectRoot,
  [Parameter(Mandatory=$true)][string]$PythonPath,
  [string]$TaskName='CampusWalk-HostSupervisor-M17',
  [ValidateRange(10,120)][int]$IntervalSeconds=30,
  [switch]$AtStartup,
  [System.Management.Automation.PSCredential]$ServiceCredential
)
$ErrorActionPreference='Stop'; Set-StrictMode -Version Latest
if($env:OS -ne 'Windows_NT'){throw 'Windows Task Scheduler registration requires Windows.'}
if($AtStartup -and !$ServiceCredential){throw 'AtStartup requires an explicit service-account credential. Configure required CW_* settings at machine scope first.'}
if(!$AtStartup -and $ServiceCredential){throw 'ServiceCredential is accepted only with -AtStartup.'}
$Root=(Resolve-Path -LiteralPath $ProjectRoot).Path
$Python=(Resolve-Path -LiteralPath $PythonPath).Path
$Backend=Join-Path $Root 'backend'
$Manage=Join-Path $Backend 'manage.py'
if(!(Test-Path -LiteralPath $Manage -PathType Leaf)){throw 'Campus Walk backend manage.py not found.'}
if(!(Test-Path -LiteralPath $Python -PathType Leaf)){throw 'Selected Python interpreter not found.'}
$Task=Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if($Task){throw 'M17 host supervisor task already exists. Review and remove it explicitly before replacing.'}
$LeaseSeconds=[Math]::Max(90,$IntervalSeconds*3)
$Arguments='-B "'+$Manage+'" cwic_host_supervisor_m17 --loop --interval '+$IntervalSeconds+' --lease-seconds '+$LeaseSeconds
$Action=New-ScheduledTaskAction -Execute $Python -Argument $Arguments -WorkingDirectory $Backend
if($AtStartup){
  $Trigger=New-ScheduledTaskTrigger -AtStartup
  $Principal=New-ScheduledTaskPrincipal -UserId $ServiceCredential.UserName -LogonType Password -RunLevel Highest
  $Password=$ServiceCredential.GetNetworkCredential().Password
}else{
  $User=[Security.Principal.WindowsIdentity]::GetCurrent().Name
  $Trigger=New-ScheduledTaskTrigger -AtLogOn -User $User
  $Principal=New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Highest
}
$Settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
if($AtStartup){
  Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -User $ServiceCredential.UserName -Password $Password -Description 'Campus Walk M17 independent host heartbeat and database-fenced worker supervision. Observes only; does not restart worker processes or move money.' | Out-Null
  $Password=$null
}else{
  Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Description 'Campus Walk M17 independent host heartbeat and database-fenced worker supervision. Observes only; does not restart worker processes or move money.' | Out-Null
}
$Registered=Get-ScheduledTask -TaskName $TaskName
if(!$Registered -or $Registered.State -eq 'Disabled'){throw 'Task Scheduler did not retain the M17 host supervisor registration.'}
Write-Host "Registered $TaskName. Trigger: $(if($AtStartup){'Windows startup under configured service account'}else{'current user logon'})." -ForegroundColor Green
Write-Host 'Verify the host heartbeat and fencing token in Owner Control before enabling CW_M17_HOST_FENCING_REQUIRED=1.' -ForegroundColor Yellow
