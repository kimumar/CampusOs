param([Parameter(Mandatory=$true)][string]$ProjectRoot,[Parameter(Mandatory=$true)][string]$Python,[Parameter(Mandatory=$true)][string]$CredentialPath,[Parameter(Mandatory=$true)][string]$LogDirectory)
$ErrorActionPreference = 'Stop'
$creds = Import-Clixml -LiteralPath $CredentialPath
foreach ($name in @('TAVILY_API_KEY','EXA_API_KEY')) {
    if ($creds[$name]) {
        $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($creds[$name])
        try { [Environment]::SetEnvironmentVariable($name,[Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr),'Process') }
        finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
    }
}
$env:CAMPUS_WALK_APPROVED_SEARCH = '1'
$env:CAMPUS_WALK_BRAVE_DAILY_LIMIT = '0'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:DJANGO_SETTINGS_MODULE = 'config.settings'
$env:DJANGO_DEBUG = '1'
$dbs = @((Join-Path $ProjectRoot 'backend\local_dev.sqlite3'),(Join-Path $ProjectRoot 'backend\db.sqlite3'),(Join-Path $ProjectRoot 'db.sqlite3')) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf }
if (@($dbs).Count -ne 1) { throw 'Exactly one local development SQLite database required' }
$env:DATABASE_URL = 'sqlite:///' + ($dbs[0] -replace '\\','/')
New-Item -ItemType Directory -Force -Path $LogDirectory | Out-Null
$log = Join-Path $LogDirectory ('worker_' + (Get-Date -Format 'yyyyMMdd') + '.log')
if (@(Get-ChildItem -LiteralPath $LogDirectory -Filter 'worker_*.log' -File | Select-Object -First 32).Count -ge 32) { throw 'Worker log retention requires review; existing evidence retained.' }
if ((Test-Path -LiteralPath $log) -and (Get-Item -LiteralPath $log).Length -ge 9MB) { throw 'Worker log capacity reached; retain existing evidence.' }
Push-Location (Join-Path $ProjectRoot 'backend')
try {
    "=== $(Get-Date -Format o) ===" | Out-File -LiteralPath $log -Append -Encoding utf8
    # The Django command masks provider errors and does not print credentials.
    & $Python -B manage.py gigs_intelligence037 --request-budget 50 2>&1 | ForEach-Object {
      if ((Get-Item -LiteralPath $log).Length -lt 9MB) {
          $line = [string]$_
          if ($line.Length -gt 4096) { $line = $line.Substring(0,4096) + ' [line truncated]' }
          $line | Out-File -LiteralPath $log -Append -Encoding utf8
      }
  }
    $rc=$LASTEXITCODE
    if ($rc -ne 0) { throw "Worker failed: $rc. See local log." }
} finally {
    Pop-Location
    Remove-Item Env:TAVILY_API_KEY,Env:EXA_API_KEY -ErrorAction SilentlyContinue
}
