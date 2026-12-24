$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$root=Join-Path $env:USERPROFILE 'Desktop\CampusOS'
$runner=Join-Path $root 'scripts\Run-CampusGigs-Weekly.ps1'
if(-not (Test-Path -LiteralPath $runner)){throw "Missing weekly runner: $runner"}
if(-not (Get-Command Register-ScheduledTask -ErrorAction SilentlyContinue)){throw 'Windows ScheduledTasks module unavailable'}
$name='CampusWalk-CampusGigs-Weekly'
$action=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "'+$runner+'"')
$trigger=New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At '08:00'
$settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 2) -MultipleInstances IgnoreNew
# ScheduledTasks accepts Limited or Highest; LeastPrivilege is NOT a valid RunLevel.
$principal=New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
$task=Get-ScheduledTask -TaskName $name -ErrorAction Stop
if(-not $task){throw 'Weekly task registration could not be verified'}
Write-Host 'Weekly Task Scheduler registration VERIFIED (Sundays 08:00 local, interactive session required).' -ForegroundColor Green

# Daily incremental source scan; same limited Windows user, no administrator rights.
$daily=Join-Path $root 'scripts\Run-CampusGigs-Daily.ps1'
if(-not (Test-Path -LiteralPath $daily)){throw "Daily runner missing: $daily"}
$dailyName='CampusWalk-CampusGigs-Daily'
$dailyAction=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "'+$daily+'"')
$dailyTrigger=New-ScheduledTaskTrigger -Daily -At '18:00'
Register-ScheduledTask -TaskName $dailyName -Action $dailyAction -Trigger $dailyTrigger -Settings $settings -Principal $principal -Force | Out-Null
if(-not (Get-ScheduledTask -TaskName $dailyName -ErrorAction Stop)){throw 'Daily task registration could not be verified'}
Write-Host 'Daily incremental scan registered (18:00 local, interactive Windows session required).' -ForegroundColor Green
