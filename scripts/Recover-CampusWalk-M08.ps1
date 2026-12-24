[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Archive,
      [Parameter(Mandatory=$true)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$ExpectedSHA256,
      [Parameter(Mandatory=$true)][string]$TargetRoot,
      [Parameter(Mandatory=$true)][string]$Run)
$ErrorActionPreference='Stop'; Set-StrictMode -Version Latest
# Narrow forward-only recovery. Never stop/restart an ambiguous process or rewrite DB bytes.
# The release policy is intentionally identical to the live installer policy.
$LiveReleaseAuthorized=$false
# An existing exact local authorization receipt is required below.
$Archive=(Resolve-Path -LiteralPath $Archive).Path
if((Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash -ine $ExpectedSHA256){throw 'Archive fingerprint mismatch.'}
$Root=(Resolve-Path -LiteralPath $TargetRoot).Path
$Run=(Resolve-Path -LiteralPath $Run).Path
if((Split-Path -Parent $Run) -ne [IO.Path]::GetFullPath($env:LOCALAPPDATA) -or (Split-Path -Leaf $Run) -notmatch '^CampusWalk-M08-Cutover-[a-f0-9]{32}$'){throw 'Exact private cutover run required.'}
. (Join-Path $PSScriptRoot 'Managed-CampusWalk-Server-M08.ps1')
$profile=Get-CWManagedServerProfile $Root
$state=Join-Path $Run 'workers.json';$backup=Join-Path $Run 'backup'
$savedLock=Join-Path $Run 'original-maintenance.json';$lock=Join-Path $profile.Runtime 'maintenance.lock'
$workerEvidence=Join-Path $Run 'worker-resume.json';$completion=Join-Path $Run 'installation-completion.json'
$receipt=Get-Content -LiteralPath (Join-Path $Run 'validation.json') -Raw|ConvertFrom-Json
if($receipt.archive_sha256 -ine $ExpectedSHA256 -or $receipt.target -ne $Root -or (Get-FileHash -LiteralPath $receipt.apk -Algorithm SHA256).Hash -ine $receipt.apk_sha256){throw 'Validation receipt mismatch.'}
# Re-stage from the trusted pinned archive instead of executing possibly changed run scripts.
$stage=Join-Path $Run ('recovery-package-'+[guid]::NewGuid().ToString('N'))
& $profile.Python -B (Join-Path $PSScriptRoot 'stage_m08.py') --archive $Archive --sha256 $ExpectedSHA256 --destination $stage
if($LASTEXITCODE -ne 0){throw 'Recovery staging failed.'}
& $profile.Python -B (Join-Path $stage 'scripts\recovery_inspector_m18.py') --run $Run --archive $Archive --sha256 $ExpectedSHA256 --target $Root
if($LASTEXITCODE -ne 0){throw 'M18 read-only recovery inspection refused. Preserve the maintenance lock and all evidence.'}
& $profile.Python -B (Join-Path $stage 'scripts\local_install_authority_m08.py') verify --package $stage --target $Root --run $Run
if($LASTEXITCODE -ne 0){throw 'Local recovery authorization missing or changed.'}
 . (Join-Path $stage 'scripts\AutoLAN-M08.ps1')
$lanPlan=Read-CWLANPlan $profile $Run $receipt
Assert-CWLANAvailable $receipt.local_ip
$guard=Join-Path $stage 'scripts\CampusWalk-WorkerGuard056y.ps1'
$recover=Join-Path $stage 'scripts\cutover_recovery_m08.py'
& $profile.Python -B (Join-Path $stage 'scripts\verify_target05612.py') $Root (Join-Path $stage 'CANDIDATE_SOURCE_SHA256.json') --installed
if($LASTEXITCODE -ne 0){throw 'Candidate source drift. No recovery mutation.'}
$journalPath=Join-Path $backup 'transaction.json'
$j=Get-Content -LiteralPath $journalPath -Raw|ConvertFrom-Json
if($j.phase -notin @('committed','candidate_restart_intent','candidate_healthy','candidate_worker_resume_intent','candidate_completed')){throw 'Not a known forward candidate phase.'}
$archivedStateHash=(Get-FileHash -LiteralPath $state -Algorithm SHA256).Hash.ToLowerInvariant()
$archivedLockHash=(Get-FileHash -LiteralPath $savedLock -Algorithm SHA256).Hash.ToLowerInvariant()
if($j.guard_fingerprints.worker_state -ne $archivedStateHash -or $j.guard_fingerprints.maintenance_lock -ne $archivedLockHash){throw 'Original journal guard evidence changed.'}
if($j.phase -eq 'candidate_worker_resume_intent' -and (Test-Path -LiteralPath "$state.resume-intent.json") -and !(Test-Path -LiteralPath $workerEvidence)){
    Confirm-CWCandidateDatabase $profile
    if($profile.IP -ne $receipt.local_ip){throw 'Recovery profile and APK LAN mismatch.'}
    if(!(Test-CWManagedServerReadiness $profile.IP)){throw 'LAN readiness not verified.'}
    if(Test-Path -LiteralPath $lock){
        $owner=Get-Content -LiteralPath $lock -Raw|ConvertFrom-Json
        if($owner.product -ne 'Campus Walk' -or $owner.state_file -ne $state -or $owner.reason -notin @('installation','resume','resume-failed')){throw 'Unrelated maintenance state; no retry.'}
    }
    # Resume checkpoints fence duplicate launches; no source/database rollback.
    & $guard -Action Resume -ProjectRoot $Root -StatePath $state -Outcome Success -ResumeEvidencePath $workerEvidence
}elseif(Test-Path -LiteralPath $lock){

    if((Get-FileHash -LiteralPath $lock -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $savedLock -Algorithm SHA256).Hash){throw 'Maintenance evidence changed.'}
    Assert-CWServerMaintenance $profile $state
    & $guard -Action AssertPaused -ProjectRoot $Root -StatePath $state
    function Advance-RecoveryPhase([string]$Phase){
        & $profile.Python -B $recover --target $Root --state $state --maintenance $lock --backup $backup --phase $Phase
        if($LASTEXITCODE -ne 0){throw 'Recovery journal transition refused.'}
    }
    if($j.phase -eq 'committed'){
        if(Get-CWVerifiedServerListener $profile){throw 'Unexpected listener before restart intent.'}
        Advance-RecoveryPhase candidate_restart_intent;$j.phase='candidate_restart_intent'
    }
    if(!(Get-CWVerifiedServerListener $profile)){
        if($j.phase -notin @('candidate_restart_intent','candidate_healthy','candidate_worker_resume_intent')){throw 'No restart authorized for this phase.'}
        $profile=Set-CWCommittedLAN $profile $Run $lanPlan $receipt $state
        Start-CWManagedServer $profile $state $Run|Out-Null
    }
    Confirm-CWCandidateDatabase $profile
    if($profile.IP -ne $receipt.local_ip){throw 'Recovery profile and APK LAN mismatch.'}
    if(!(Test-CWManagedServerReadiness $profile.IP)){throw 'LAN readiness not verified.'}
    if($j.phase -eq 'candidate_restart_intent'){Advance-RecoveryPhase candidate_healthy;$j.phase='candidate_healthy'}
    if($j.phase -eq 'candidate_healthy'){Advance-RecoveryPhase candidate_worker_resume_intent;$j.phase='candidate_worker_resume_intent'}
    if($j.phase -ne 'candidate_worker_resume_intent' -or (Test-Path -LiteralPath $workerEvidence)){throw 'Ambiguous resume state; preserve evidence.'}
    Confirm-CWCandidateDatabase $profile
    & $guard -Action Resume -ProjectRoot $Root -StatePath $state -Outcome Success -ResumeEvidencePath $workerEvidence
}
if((Test-Path -LiteralPath $lock) -or !(Test-Path -LiteralPath $workerEvidence -PathType Leaf)){throw 'Worker restoration unverified.'}
Confirm-CWCandidateDatabase $profile
Assert-CWLANAvailable $receipt.local_ip
if($profile.IP -ne $receipt.local_ip -or !(Test-CWManagedServerReadiness $receipt.local_ip)){throw 'APK LAN binding not verified.'}
# Deterministic destination; never overwrite another APK. Completion receipt is idempotent.
$apk=Join-Path ([Environment]::GetFolderPath('Desktop')) ((Split-Path -Leaf $Run)+'-debug.apk')
if(Test-Path -LiteralPath $completion){$existing=Get-Content -LiteralPath $completion -Raw|ConvertFrom-Json;$apk=[string]$existing.apk;if(!$apk){throw 'Existing receipt lacks candidate APK.'}}
    & $profile.Python -B (Join-Path $stage 'scripts\publish_verified_apk_r22.py') --source $receipt.apk --destination $apk --sha256 $receipt.apk_sha256
    if($LASTEXITCODE -ne 0){throw 'Verified APK delivery refused; preserve forward recovery evidence.'}
& $profile.Python -B $recover --target $Root --state $state --maintenance $savedLock --backup $backup --finalize --resume-evidence $workerEvidence --receipt $completion --archive-sha $ExpectedSHA256.ToLowerInvariant() --apk $apk --apk-sha $receipt.apk_sha256
if($LASTEXITCODE -ne 0){throw 'Receipt completion refused.'}
Write-Host "Verified forward recovery receipt: $completion"
