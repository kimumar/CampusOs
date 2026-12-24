$cwMaintenanceLock=Join-Path $env:LOCALAPPDATA 'CampusWalk-LiveRuntime\maintenance.lock'
if(Test-Path -LiteralPath $cwMaintenanceLock){Write-Output 'Campus Walk maintenance window active; scheduled worker safely skipped.';exit 0}
$cwActive=Join-Path $env:LOCALAPPDATA 'CampusWalk-LiveRuntime\active.json'
if(Test-Path -LiteralPath $cwActive){
  $cw=Get-Content -LiteralPath $cwActive -Raw | ConvertFrom-Json
  & $cw.python -I -B $cw.launcher 'daily' $cw.profile
  exit $LASTEXITCODE
}
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$root=Join-Path $env:USERPROFILE 'Desktop\CampusOS'
$backend=Join-Path $root 'backend'
if(-not (Test-Path -LiteralPath (Join-Path $backend 'manage.py'))){throw 'Campus Walk backend not found'}
$py=$null
foreach($p in @((Join-Path $root '.venv\Scripts\python.exe'),(Join-Path $backend '.venv\Scripts\python.exe'))){if(Test-Path -LiteralPath $p){$py=$p;break}}
if(-not $py){throw 'Existing Python virtual environment not found'}
$logs=Join-Path $root 'logs';New-Item -ItemType Directory -Path $logs -Force | Out-Null
$log=Join-Path $logs ('gigs_daily_'+(Get-Date -Format 'yyyyMMdd_HHmmss')+'.log')
Get-ChildItem -LiteralPath $logs -Filter 'gigs_daily_*.log' -File | Sort-Object LastWriteTime -Descending | Select-Object -Skip 12 | Remove-Item -Force -ErrorAction SilentlyContinue
$env:DJANGO_DEBUG='1';if(-not $env:DJANGO_SECRET_KEY){$env:DJANGO_SECRET_KEY='campus-walk-local-testing-only'}
if(-not $env:DJANGO_ALLOWED_HOSTS){$env:DJANGO_ALLOWED_HOSTS='127.0.0.1,localhost'}
Push-Location $backend
try{
  & $py manage.py gigs_daily_refresh *>> $log
  $code=$LASTEXITCODE
  & $py manage.py referral_payout_audit *>> $log
  $payoutCode=$LASTEXITCODE
  Get-Content -LiteralPath $log | Select-Object -Last 20
  if($code -ne 0){throw "Daily refresh failed; log $log"}
  if($payoutCode -ne 0){throw "Payout audit failed; log $log"}
}finally{Pop-Location}
