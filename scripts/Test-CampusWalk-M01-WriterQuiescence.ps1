[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$TargetRoot,[Parameter(Mandatory=$true)][string]$GuardState)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
# Read-only diagnostic, not proof of continuously-held writer exclusion.
# Do not kill unknown processes or release the existing maintenance lock.
$root=(Resolve-Path -LiteralPath $TargetRoot).Path
$guard=(Resolve-Path -LiteralPath $GuardState).Path
$lock=Join-Path $env:LOCALAPPDATA 'CampusWalk-LiveRuntime\maintenance.lock'
if (!(Test-Path -LiteralPath $lock -PathType Leaf)) { throw 'Maintenance lock absent' }
$owner=Get-Content -LiteralPath $lock -Raw | ConvertFrom-Json
if ([string]$owner.state_file -ne $guard) { throw 'Maintenance lock is not owned by this guard state' }
$db=Join-Path $root 'backend\local_dev.sqlite3'
if (!(Test-Path -LiteralPath $db -PathType Leaf)) { throw 'Expected local SQLite database missing' }
foreach ($suffix in @('-wal','-shm','-journal')) {
    if (Test-Path -LiteralPath ($db+$suffix)) { throw 'SQLite sidecar remains; do not replace database' }
}
# Refuse all other Python interpreter processes, not merely processes whose
# command line mentions a root. Relative manage.py commands can hide ownership.
$processes=@(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object { $_.Name -match '^(python(?:w|[0-9.]*)?|py|uvicorn|gunicorn|waitress-serve)\.exe$' })
if ($processes.Count -gt 0) { throw 'Potential database writers remain. No process was terminated.' }
$listeners=@(Get-NetTCPConnection -State Listen -ErrorAction Stop | Where-Object { $_.LocalPort -eq 8000 })
if ($listeners.Count -gt 0) { throw 'Local API port still has a listener. No process was terminated.' }
# A momentary file-sharing probe cannot ensure no future writer opens the DB.
$handle=[System.IO.File]::Open($db,[System.IO.FileMode]::Open,[System.IO.FileAccess]::Read,[System.IO.FileShare]::None)
try { Write-Output 'Point-in-time local writer diagnostic passed; continuous exclusion and live authorization remain outstanding.' }
finally { $handle.Dispose() }
