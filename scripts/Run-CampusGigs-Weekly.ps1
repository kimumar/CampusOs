$cwMaintenanceLock=Join-Path $env:LOCALAPPDATA 'CampusWalk-LiveRuntime\maintenance.lock'
if(Test-Path -LiteralPath $cwMaintenanceLock){Write-Output 'Campus Walk maintenance window active; scheduled worker safely skipped.';exit 0}
$cwActive=Join-Path $env:LOCALAPPDATA 'CampusWalk-LiveRuntime\active.json'
if(Test-Path -LiteralPath $cwActive){
  $cw=Get-Content -LiteralPath $cwActive -Raw | ConvertFrom-Json
  & $cw.python -I -B $cw.launcher 'weekly' $cw.profile
  exit $LASTEXITCODE
}
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$root = Join-Path $env:USERPROFILE 'Desktop\CampusOS'
$backend = Join-Path $root 'backend'
if (-not (Test-Path -LiteralPath (Join-Path $backend 'manage.py'))) { throw 'Campus Walk Django backend not found' }
$pyCandidates=@((Join-Path $root '.venv\Scripts\python.exe'),(Join-Path $backend '.venv\Scripts\python.exe'))
$python=$null
foreach($candidate in $pyCandidates){ if(Test-Path -LiteralPath $candidate){$python=$candidate;break} }
if (-not $python) { throw 'Virtual-environment python.exe not found. Scheduled refresh needs the existing project .venv.' }
$logDir=Join-Path $root 'logs'
New-Item -Path $logDir -ItemType Directory -Force | Out-Null
$log=Join-Path $logDir ('gigs_weekly_'+(Get-Date -Format 'yyyyMMdd_HHmmss')+'.log')
if (@(Get-ChildItem -LiteralPath $logDir -Filter 'gigs_weekly_*.log' -File | Select-Object -First 12).Count -ge 12) { throw 'Worker log retention requires review; existing evidence retained.' }
if ((Test-Path -LiteralPath $log) -and (Get-Item -LiteralPath $log).Length -ge 9MB) { throw 'Worker log capacity reached; retain existing evidence.' }
$env:DJANGO_DEBUG='1'
if(-not $env:DJANGO_SECRET_KEY){$env:DJANGO_SECRET_KEY='campus-walk-local-testing-only'}
if(-not $env:DJANGO_ALLOWED_HOSTS){$env:DJANGO_ALLOWED_HOSTS='127.0.0.1,localhost'}
Push-Location $backend
try{
  "Start: $(Get-Date -Format o)" | Out-File -LiteralPath $log -Encoding UTF8
  & $python manage.py gigs_weekly_refresh --target 1000 2>&1 | ForEach-Object {
      if ((Get-Item -LiteralPath $log).Length -lt 9MB) {
          $line = [string]$_
          if ($line.Length -gt 4096) { $line = $line.Substring(0,4096) + ' [line truncated]' }
          $line | Out-File -LiteralPath $log -Append -Encoding utf8
      }
  }
  $exit=$LASTEXITCODE
  Get-Content -LiteralPath $log | Select-Object -Last 25
  if($exit -ne 0){throw "Weekly refresh failed. Log: $log"}
} finally { Pop-Location }
