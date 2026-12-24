$cwMaintenanceLock=Join-Path $env:LOCALAPPDATA 'CampusWalk-LiveRuntime\maintenance.lock'
if(Test-Path -LiteralPath $cwMaintenanceLock){Write-Output 'Campus Walk maintenance window active; scheduled worker safely skipped.';exit 0}
$ErrorActionPreference='Stop'
$cwActive=Join-Path $env:LOCALAPPDATA 'CampusWalk-LiveRuntime\active.json'
if (!(Test-Path -LiteralPath $cwActive)) { throw 'Campus Walk live runtime not active' }
$cw=Get-Content -LiteralPath $cwActive -Raw | ConvertFrom-Json
& $cw.python -I -B $cw.launcher 'autopilot' $cw.profile
exit $LASTEXITCODE
