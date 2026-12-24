[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Archive,
      [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$ExpectedSHA256,
      [Parameter(Mandatory=$true)][string]$TargetRoot,[switch]$RetainValidatedAPK)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$Archive=(Resolve-Path -LiteralPath $Archive).Path
$Root=(Resolve-Path -LiteralPath $TargetRoot).Path
$Package=(Resolve-Path -LiteralPath (Split-Path -Parent $PSScriptRoot)).Path
if((Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash -ine $ExpectedSHA256){throw 'Archive fingerprint mismatch.'}
if(!(Test-Path -LiteralPath (Join-Path $Root 'backend\manage.py') -PathType Leaf) -or !(Test-Path -LiteralPath (Join-Path $Root 'mobile\pubspec.yaml') -PathType Leaf)){throw 'Open the CampusOS project root in VS Code.'}
if($Package -eq $Root){throw 'Validation package must be separate from installed project.'}
$Run=Split-Path -Parent $Package
$State=Join-Path $Run 'workers.json'
$Evidence=Join-Path $Run 'worker-resume.json'
$Backup=Join-Path $Run 'backup\local_dev.sqlite3'
$PreflightLock=Join-Path $Run 'resolved-preflight-pubspec.lock'
$Lock=Join-Path $env:LOCALAPPDATA 'CampusWalk-LiveRuntime\maintenance.lock'
if(Test-Path -LiteralPath $Lock){throw "Existing maintenance session detected. Preserve its state; no new pause: $Lock"}
$Guard=Join-Path $PSScriptRoot 'CampusWalk-WorkerGuard056y.ps1'
$Runner=Join-Path $PSScriptRoot 'Install-CampusWalk-M08-Unified.ps1'
$Verifier=Join-Path $PSScriptRoot 'verify_target05612.py'
$Baseline=Join-Path $Package 'BASELINE_SOURCE_SHA256.json'
$PSExe=Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
. (Join-Path $PSScriptRoot 'Managed-CampusWalk-Server-M08.ps1')
$Profile=Get-CWManagedServerProfile $Root
$Python=$Profile.Python
& $Python -B (Join-Path $PSScriptRoot 'check_m01_package.py') $Package
if($LASTEXITCODE -ne 0){throw 'Internal package verification failed.'}
function Confirm-R10Baseline {
    param([string]$Phase)
    $report=Join-Path $Run ("baseline-$Phase.json")
    $raw=@(& $Python -B $Verifier $Root $Baseline --installed --validation-inventory)
    $code=$LASTEXITCODE
    $raw | Set-Content -LiteralPath $report -Encoding UTF8
    if($code -ne 0){
        $export=Join-Path ([Environment]::GetFolderPath('Desktop')) ("CampusWalk_Baseline_Failure_"+(Split-Path -Leaf $Run)+"-$Phase.json")
        Copy-Item -LiteralPath $report -Destination $export
        $raw | ForEach-Object {Write-Host $_}
        throw "R10 baseline verification failed. Full report exported: $export"
    }
    $result=($raw -join "`n")|ConvertFrom-Json
    Write-Host "R10 source fingerprints: $($result.matched_paths)/$($result.expected_paths). Reviewed local legacy paths: $(@($result.legacy_files_requiring_live_reconciliation).Count). Full report: $report" -ForegroundColor Green
}
function Confirm-BackendHealth {
    if(!(Get-CWVerifiedServerListener $Profile)){throw 'Verified Campus Walk backend not running.'}
    if(!(Test-CWManagedServerHealth '127.0.0.1') -or !(Test-CWManagedServerHealth $Profile.IP)){throw 'Campus Walk backend health verification failed.'}
}
Confirm-R10Baseline 'before-pause'
Confirm-BackendHealth
$Database=Get-CWVerifiedLocalDatabase $Profile
# Discover Flutter, SDK, reference APK and Trust configuration before downtime.
# Do not let imported Python modules create unlisted package files.
$oldBytecode=$env:PYTHONDONTWRITEBYTECODE
$env:PYTHONDONTWRITEBYTECODE='1'
$Paused=$false;$Passed=$false
$Receipt=Join-Path $Run 'retained-validation-apk.json'
try {
    Write-Host 'CHECKING NATIVE PREREQUISITES BEFORE PAUSING WORKERS' -ForegroundColor Cyan
    & $PSExe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'Install-CampusWalk-05611B.ps1') -TargetRoot $Root -PythonPath $Python -LocalIP $Profile.IP -ProfileOnly -ProbeDependencies -PreflightLock $PreflightLock -EvidenceDirectory $Run
    if($LASTEXITCODE -ne 0){throw "Native prerequisite check failed. No workers paused; review native logs: $Run"}
    if(!(Test-Path -LiteralPath $PreflightLock -PathType Leaf)){throw 'Resolved preflight lock evidence missing; no workers paused.'}
    $PreflightLockSHA256=(Get-FileHash -LiteralPath $PreflightLock -Algorithm SHA256).Hash.ToLowerInvariant()
    Confirm-R10Baseline 'after-prerequisites'
    Confirm-BackendHealth
    $Database=Get-CWVerifiedLocalDatabase $Profile
    & $Guard -Action Probe -ProjectRoot $Root -StatePath $State
    Write-Host 'PAUSING CAMPUS WALK WORKERS' -ForegroundColor Cyan
    & $Guard -Action Pause -ProjectRoot $Root -StatePath $State -TimeoutSeconds 900
    $Paused=$true
    & $Guard -Action AssertPaused -ProjectRoot $Root -StatePath $State
    Confirm-R10Baseline 'paused'
    $Database=Get-CWVerifiedLocalDatabase $Profile
    Write-Host 'CREATING CONSISTENT SQLITE BACKUP' -ForegroundColor Cyan
    & $Python -B (Join-Path $PSScriptRoot 'backup_sqlite056y.py') --source $Database --destination $Backup
    if($LASTEXITCODE -ne 0){throw 'Database backup failed.'}
    Get-FileHash -LiteralPath $Backup -Algorithm SHA256|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $Run 'database-backup-sha256.json') -Encoding UTF8
    Write-Host 'STARTING ISOLATED NATIVE VALIDATION' -ForegroundColor Cyan
    $validationArgs=@('-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',$Runner,'-Archive',$Archive,'-ExpectedSHA256',$ExpectedSHA256,'-TargetRoot',$Root,'-PythonPath',$Python,'-LocalIP',$Profile.IP,'-PreflightLock',$PreflightLock,'-PreflightLockSHA256',$PreflightLockSHA256,'-EvidenceDirectory',$Run)
    if($RetainValidatedAPK){$validationArgs+=@('-ValidationReceiptPath',$Receipt)}
    & $PSExe @validationArgs
    if($LASTEXITCODE -ne 0){throw "Native validation failed. Review native logs: $Run"}
    $Passed=$true
} finally {
    $env:PYTHONDONTWRITEBYTECODE=$oldBytecode
    try {
        if($Paused){
            Confirm-R10Baseline 'before-resume'
            Assert-CWServerMaintenance $Profile $State
            Confirm-BackendHealth
            $Outcome=if($Passed){'Success'}else{'RollbackVerified'}
            # Validation never applies live mutations; rollback outcome means original source was verified.
            & $Guard -Action Resume -ProjectRoot $Root -StatePath $State -Outcome $Outcome -ResumeEvidencePath $Evidence
            if(Test-Path -LiteralPath $Lock){throw 'Maintenance lock remains after restoration.'}
            Write-Host 'WORKERS RESTORED' -ForegroundColor Green
        } elseif(Test-Path -LiteralPath $Lock){
            Write-Warning 'Maintenance session remains. Do not restart workers manually or delete the lock.'
        }
    } finally {Write-Host "Preserved baseline reports, backup and recovery evidence: $Run" -ForegroundColor Yellow}
}
if($Passed){Write-Host 'NATIVE VALIDATION COMPLETED. LIVE INSTALLATION AND PRODUCTION AUTHORIZATION: FALSE.' -ForegroundColor Green}

if($Passed -and $RetainValidatedAPK){
    $r=Get-Content -LiteralPath $Receipt -Raw|ConvertFrom-Json
    if($r.archive_sha256 -ine $ExpectedSHA256 -or $r.target -ne $Root -or (Get-FileHash -LiteralPath $r.apk -Algorithm SHA256).Hash -ine $r.apk_sha256){throw 'Retained validation APK receipt mismatch.'}
    Write-Host "Private validated debug APK retained: $($r.apk)" -ForegroundColor Green
    Write-Host "APK receipt: $Receipt. Not for installation against R10; no release authorization." -ForegroundColor Yellow
}
