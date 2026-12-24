[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Archive,
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-Fa-f0-9]{64}$')][string]$ExpectedSHA256,
 [Parameter(Mandatory=$true)][string]$TargetRoot,[string]$ReferenceAPK='',
 [string]$LocalIP='',[string]$DartDefinesFile='',[string]$PythonPath='',[string]$PreflightLock='',[string]$PreflightLockSHA256='',[string]$EvidenceDirectory='',[switch]$Install,[string]$ValidationReceiptPath='', [string]$LegacyApproval='', [string]$LegacyApprovalSHA256='',[switch]$ArchiveReviewedLegacy,[switch]$ReuseReportedAcceptance,[string]$PostgresRestoreEvidence='', [string]$PostgresEncryptedBackup='', [string]$AttestedBy='', [string]$OwnerAttestation='', [ValidatePattern('^[a-f0-9]{32}$')][string]$CutoverRunID, [switch]$LocalSQLiteAcceptance, [string]$M19EvidenceDirectory='',[switch]$OwnerRiskLocal,[switch]$LostHistoryRecovery,[ValidatePattern('^[a-f0-9]{64}$')][string]$RecoveryReferenceSHA256)
$ErrorActionPreference='Stop'; Set-StrictMode -Version Latest
# M16–M18 and inherited M09–M15 release gates are checked before any worker pause.
# Local authorization is created only after exact native acceptance, reviewed legacy
# preservation and independent R10 database proof. Production gates are separate.
$LiveReleaseAuthorized=$false
$TargetRoot=(Resolve-Path -LiteralPath $TargetRoot).Path
$Archive=(Resolve-Path -LiteralPath $Archive).Path
if((Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash -ine $ExpectedSHA256){throw 'Archive fingerprint mismatch'}
$opts=@{Archive=$Archive;ExpectedSHA256=$ExpectedSHA256;TargetRoot=$TargetRoot;ReferenceAPK=$ReferenceAPK;LocalIP=$LocalIP;DartDefinesFile=$DartDefinesFile;PythonPath=$PythonPath;PreflightLock=$PreflightLock;PreflightLockSHA256=$PreflightLockSHA256;EvidenceDirectory=$EvidenceDirectory}
if($LostHistoryRecovery -and (!$Install -or !$OwnerRiskLocal -or !$LocalSQLiteAcceptance -or !$ReferenceAPK -or !$RecoveryReferenceSHA256)){throw 'Lost-history recovery requires explicit local owner-risk installation and pinned APK reference.'}
if(!$LostHistoryRecovery -and $RecoveryReferenceSHA256){throw 'Unexpected recovery reference fingerprint.'}
if(!$Install){
    if($ValidationReceiptPath){$opts.ValidationReceiptPath=$ValidationReceiptPath}
    & (Join-Path $PSScriptRoot 'Invoke-CampusWalk-M08.ps1') @opts;return
}
if($ValidationReceiptPath){throw 'External receipt path is validation-only.'}
if(!$ArchiveReviewedLegacy -and (!$LegacyApproval -or $LegacyApprovalSHA256 -notmatch '^[a-fA-F0-9]{64}$')){throw 'Explicit legacy archival consent or reviewed path/hash manifest required.'}
if($LegacyApproval){$LegacyApproval=(Resolve-Path -LiteralPath $LegacyApproval).Path;if((Get-FileHash -LiteralPath $LegacyApproval -Algorithm SHA256).Hash -ine $LegacyApprovalSHA256){throw 'Legacy approval fingerprint mismatch.'}}
if(!$CutoverRunID){$CutoverRunID=[guid]::NewGuid().ToString('N')}
$run=Join-Path $env:LOCALAPPDATA ('CampusWalk-M08-Cutover-'+$CutoverRunID)
if(Test-Path -LiteralPath $run){throw 'Existing cutover run; never reuse an interrupted transaction.'}
New-Item -ItemType Directory -Path $run|Out-Null
# Windows-private recovery root. Hard-linked legacy files retain their own ACLs;
# the enclosing directory restricts traversal to this user and SYSTEM.
$identity=[Security.Principal.WindowsIdentity]::GetCurrent().User
$acl=New-Object Security.AccessControl.DirectorySecurity
$acl.SetOwner($identity)
$acl.SetAccessRuleProtection($true,$false)
foreach($sid in @($identity,([Security.Principal.SecurityIdentifier]::new('S-1-5-18')))){
    $rule=[Security.AccessControl.FileSystemAccessRule]::new($sid,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
    $acl.AddAccessRule($rule)
}
Set-Acl -LiteralPath $run -AclObject $acl
if(!(Get-Acl -LiteralPath $run).AreAccessRulesProtected){throw 'Private recovery ACL not established.'}
$review=Join-Path $run 'legacy-approved.json'
. (Join-Path $PSScriptRoot 'Managed-CampusWalk-Server-M08.ps1')
$profile=Get-CWManagedServerProfile $TargetRoot
$opts.PythonPath=$profile.Python

$opts.EvidenceDirectory=$run
$stage=Join-Path $run 'package';$state=Join-Path $run 'workers.json';$backup=Join-Path $run 'backup'
& $profile.Python -B (Join-Path $PSScriptRoot 'stage_m08.py') --archive $Archive --sha256 $ExpectedSHA256 --destination $stage
if($LASTEXITCODE -ne 0){throw 'Cutover staging failed'}
if(Test-Path -LiteralPath (Join-Path $stage 'handoff\APPROVED_ARTIFACT_DEFERRAL_R277.json')){throw 'M46A external artifact certification pending; no installation or worker pause authorized, including owner risk.'}
if(Test-Path -LiteralPath (Join-Path $stage 'handoff\R56_NO_LIVE_CUTOVER.md')){throw 'R56 Group A source acceptance remains incomplete; no live installation or worker pause authorized.'}
if($OwnerRiskLocal -and !$LocalSQLiteAcceptance){throw 'Owner risk acceptance is restricted to local SQLite.'}
$scope=if($OwnerRiskLocal){'local_sqlite_owner_risk'}elseif($LocalSQLiteAcceptance){'local_sqlite'}else{'full'}
$requiredAttestation=if($OwnerRiskLocal){'I accept the documented incomplete source and deferred security scans for this exact local SQLite installation only; public production is not authorized.'}else{'I approve this exact candidate for local installation after reviewing the attached evidence.'}
if(!$AttestedBy -or $OwnerAttestation -cne $requiredAttestation){throw 'Explicit owner attestation required before local installation.'}
if($Install){
    $sourceGate=@(& $profile.Python -B (Join-Path $stage 'scripts\release_gate_m18.py') --package $stage --source-only --scope $scope)
    $sourceExit=$LASTEXITCODE
    if($sourceExit -ne 0 -and !($OwnerRiskLocal -and $sourceExit -eq 2)){throw 'M18 release gate refused installation. No workers paused.'}
    $sourceReport=($sourceGate -join "`n"|ConvertFrom-Json -ErrorAction Stop)
    if($OwnerRiskLocal){
        if(!$sourceReport.owner_risk -or $sourceReport.acceptance_scope -ne $scope -or $sourceReport.production_authorized -ne $false){throw 'Owner-risk source inspection invalid'}
        Write-Warning 'Owner-risk local mode: source completeness is not certified; Gitleaks, k6 and ZAP are deferred. Native acceptance remains mandatory.'
        [IO.File]::WriteAllText((Join-Path $run 'owner-risk-source-inspection.json'),($sourceReport|ConvertTo-Json -Depth 12),[Text.UTF8Encoding]::new($false))
    }
}
if(!$LocalSQLiteAcceptance -and (!$PostgresRestoreEvidence -or !$PostgresEncryptedBackup)){throw 'Full acceptance requires hash-bound PostgreSQL restore evidence.'}
if(!$OwnerRiskLocal){
    if(!$M19EvidenceDirectory){throw 'Exact M19 scanner evidence directory required; no workers paused.'}
    $M19EvidenceDirectory=(Resolve-Path -LiteralPath $M19EvidenceDirectory).Path
}elseif($M19EvidenceDirectory){throw 'Use the normal acceptance scope to submit verified scanner evidence.'}
# R56 uses the exact successful R55 receipt, source and delivered APK.
$incrementalPin=Join-Path $stage 'baseline\R55_INSTALLATION_PIN.json'
if(Test-Path -LiteralPath $incrementalPin -PathType Leaf){
    if($LostHistoryRecovery){throw 'R56 requires the exact R55 transaction and APK; historical M08 recovery is not a substitute.'}
    $pin=Get-Content -LiteralPath $incrementalPin -Raw|ConvertFrom-Json
    $oldRun=Join-Path $env:LOCALAPPDATA ('CampusWalk-M08-Cutover-'+$pin.transaction_id)
    if(!$ReferenceAPK){$ReferenceAPK=Join-Path ([Environment]::GetFolderPath('Desktop')) ('CampusWalk-M08-Cutover-'+$pin.transaction_id+'-debug.apk')}
    $opts.ReferenceAPK=$ReferenceAPK
    $baselineOutput=@(& $profile.Python -B (Join-Path $stage 'scripts\incremental_baseline_r56.py') --package $stage --target $TargetRoot --run $oldRun --reference $ReferenceAPK)
    if($LASTEXITCODE -ne 0){throw 'R55 incremental baseline verification failed; no workers paused.'}
}else{
# Validate the actual completed M08 baseline, not a pre-M08 installer assumption.
$pin=Get-Content -LiteralPath (Join-Path $stage 'handoff\R17_COMPLETED_M08_BASELINE.json') -Raw|ConvertFrom-Json
$oldRun=Join-Path $env:LOCALAPPDATA ('CampusWalk-M08-Cutover-'+$pin.transaction_id)
if(!$ReferenceAPK){$ReferenceAPK=Join-Path ([Environment]::GetFolderPath('Desktop')) ('CampusWalk-M08-Cutover-'+$pin.transaction_id+'-debug.apk')}
$opts.ReferenceAPK=$ReferenceAPK
if($LostHistoryRecovery){
    $original=Join-Path ([Environment]::GetFolderPath('Desktop')) ('CampusWalk-M08-Cutover-'+$pin.transaction_id+'-debug.apk')
    $baselineOutput=@(& $profile.Python -B (Join-Path $stage 'handoff\verify_lost_history_r54.py') --target $TargetRoot --run $oldRun --original $original --reference $ReferenceAPK --reference-sha256 $RecoveryReferenceSHA256)
    if($LASTEXITCODE -ne 0){throw 'R54 source rebaseline or surviving evidence verification failed; no workers paused.'}
}else{
$baselineArgs=@('--target',$TargetRoot,'--run',$oldRun,'--reference-apk',$ReferenceAPK)
if($OwnerRiskLocal -and !(Test-Path -LiteralPath $ReferenceAPK)){
    $evidencePin=Get-Content -LiteralPath (Join-Path $stage 'handoff\R53_REFERENCE_EVIDENCE_PIN.json') -Raw|ConvertFrom-Json
    $referenceEvidence=Join-Path $env:LOCALAPPDATA $evidencePin.relative_log
    $baselineArgs+=@('--reference-evidence',$referenceEvidence)
    $opts.ReferenceAPK=''
    $opts.ReferenceEvidence=$referenceEvidence
}
$baselineOutput=@(& $profile.Python -B (Join-Path $stage 'handoff\verify_completed_m08_r17.py') @baselineArgs)
if($LASTEXITCODE -ne 0){throw 'Completed M08 baseline verification failed; no workers paused.'}
}
}
$baselineRecord=($baselineOutput -join "`n"|ConvertFrom-Json -ErrorAction Stop)
[IO.File]::WriteAllText((Join-Path $run 'historical-baseline-verification.json'),($baselineRecord|ConvertTo-Json -Depth 8),[Text.UTF8Encoding]::new($false))
# Verify all scanner evidence before expensive native build or maintenance.
if(!$OwnerRiskLocal){
    & $profile.Python -B (Join-Path $stage 'scripts\m19_acceptance_r18.py') --package $stage --sha256 ($ExpectedSHA256.ToLowerInvariant()) --evidence $M19EvidenceDirectory --verify-only
    if($LASTEXITCODE -ne 0){throw 'M19 scanner artifacts rejected; no workers paused.'}
}
if(Test-Path -LiteralPath (Join-Path $profile.Runtime 'maintenance.lock')){throw 'Existing maintenance session; recover it before any new validation.'}
# Verify the actual publication filesystem before a lengthy build or any maintenance.
foreach($directory in @($run,([Environment]::GetFolderPath('Desktop')))){
    & $profile.Python -B (Join-Path $stage 'scripts\publish_verified_apk_r22.py') --probe $directory
    if($LASTEXITCODE -ne 0){throw 'Create-only receipt/APK publication preflight failed; no workers paused.'}
}
$authority=Join-Path $stage 'scripts\local_install_authority_m08.py'
$null=Get-CWVerifiedLocalDatabase $profile
# Guard and disk preflight before lengthy validation, no live mutations.
& (Join-Path $stage 'scripts\CampusWalk-WorkerGuard056y.ps1') -Action Probe -ProjectRoot $TargetRoot -StatePath $state
if((Get-Item -LiteralPath $TargetRoot).PSDrive.Root -ne (Get-Item -LiteralPath $run).PSDrive.Root){throw 'Same-volume private legacy archive required; no maintenance started.'}
$null=Get-CWVerifiedServerListener $profile
if(!(Test-CWManagedServerReadiness '127.0.0.1')){throw 'Existing loopback server readiness not established.'}
. (Join-Path $stage 'scripts\AutoLAN-M08.ps1')
$selectedIP=Select-CWCurrentLAN $profile $LocalIP
$opts.LocalIP=$selectedIP
$opts.AutoLanPreviousIP=$profile.IP
$lanPlan=New-CWLANPlan $profile $run $selectedIP
$opts.AutoLanPlanSHA256=$lanPlan.Hash
Write-Host "AUTOLAN: $($profile.IP) -> $selectedIP (no live profile changed)" -ForegroundColor Cyan
if($LegacyApproval){
    Copy-Item -LiteralPath $LegacyApproval -Destination $review
    if((Get-FileHash -LiteralPath $review -Algorithm SHA256).Hash -ine $LegacyApprovalSHA256){throw 'Copied legacy approval mismatch.'}
}else{
    & $profile.Python -B $authority inventory --package $stage --target $TargetRoot --run $run
    if($LASTEXITCODE -ne 0){throw 'Reviewed inventory preflight failed.'}
}
$LegacyApprovalSHA256=(Get-FileHash -LiteralPath $review -Algorithm SHA256).Hash.ToLowerInvariant()
# M18: independently compare the installed legacy inventory with the exact owner-reviewed path/hash receipt. Read-only.
$legacyReport=Join-Path $run 'legacy-reconciliation-preflight.json'
& $profile.Python -B (Join-Path $stage 'scripts\legacy_reconciliation_acceptance_m18.py') --package $stage --target $TargetRoot --approval $review --output $legacyReport
if($LASTEXITCODE -ne 0){throw 'M18 legacy reconciliation preflight failed; no workers paused and no installed files changed.'}
# Fail fast before lengthy native build, then repeat the effective DB proof immediately before maintenance.
function Get-CWEffectiveR10Proof([string]$Path){
    $before=Get-CWVerifiedServerListener $profile
    if(!$before){throw 'No verified R10 listener'}
    & $profile.Python -B (Join-Path $stage 'scripts\r10_open_database_m08.py') --target $TargetRoot --pid $before.ProcessId --output $Path
    if($LASTEXITCODE -ne 0){throw 'R10 effective database proof failed; no maintenance started.'}
    $after=Get-CWVerifiedServerListener $profile
    if(!$after -or $after.ProcessId -ne $before.ProcessId -or $after.CreationDate -ne $before.CreationDate){throw 'R10 listener changed during proof.'}
    $null=Get-CWVerifiedLocalDatabase $profile
}
Get-CWEffectiveR10Proof (Join-Path $run 'r10-database-preflight.json')
# M18: snapshot the effective local SQLite DB, run Django migrations only on the
# frozen copy, then restore that copy into a second isolated SQLite file.
# The installed DB remains read-only throughout this pre-maintenance rehearsal.
$dbRehearsal=Join-Path $run 'database-recovery-rehearsal'
& $profile.Python -B (Join-Path $stage 'scripts\database_recovery_m18.py') --source-db (Join-Path $TargetRoot 'backend\local_dev.sqlite3') --backend-root (Join-Path $stage 'backend') --evidence-dir $dbRehearsal --python $profile.Python --effective-db-proof (Join-Path $run 'r10-database-preflight.json') --target $TargetRoot
if($LASTEXITCODE -ne 0){throw 'M18 isolated database migration/restore rehearsal failed; no workers paused and no installed database modified.'}
# Run the cumulative portable engineering suite on every fresh native attempt, not only APK reuse.
$portableLog=Join-Path $run 'Portable_Engineering_Tests.txt'
Push-Location -LiteralPath $stage
try{
    $priorPreference=$ErrorActionPreference;$ErrorActionPreference='Continue'
    & $profile.Python -B -m unittest discover -s (Join-Path $stage 'scripts') -p 'test_*.py' -v 2>&1 | ForEach-Object {if($_ -is [System.Management.Automation.ErrorRecord]){$_.Exception.Message}else{$_.ToString()}} | Tee-Object -FilePath $portableLog -ErrorAction Stop | ForEach-Object {Write-Host $_}
    $portableCode=$LASTEXITCODE;Add-Content -LiteralPath $portableLog -Value "EXIT CODE: $portableCode" -ErrorAction Stop
    if($portableCode -ne 0){throw 'Cumulative portable engineering suite failed; no workers paused.'}
    Push-Location -LiteralPath (Join-Path $stage 'backend')
    try{
        $env:PYTHONPATH=(Join-Path $stage 'backend')
        & $profile.Python -B -m unittest cwic.test_host_supervision_rules_m17 -v 2>&1 | ForEach-Object {if($_ -is [System.Management.Automation.ErrorRecord]){$_.Exception.Message}else{$_.ToString()}} | Tee-Object -FilePath $portableLog -Append -ErrorAction Stop | ForEach-Object {Write-Host $_}
        $fenceCode=$LASTEXITCODE;Add-Content -LiteralPath $portableLog -Value "M17 RULES EXIT CODE: $fenceCode" -ErrorAction Stop
        if($fenceCode -ne 0){throw 'M17 pure fencing rules failed; no workers paused.'}
    }finally{Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue;Pop-Location}
}finally{$ErrorActionPreference=$priorPreference;Pop-Location}
& $profile.Python -I -B (Join-Path $stage 'scripts\native_preflight_m08.py') --database (Join-Path $TargetRoot 'backend\local_dev.sqlite3') --workspace $run --temp $env:TEMP --package-bytes ((Get-ChildItem -LiteralPath $stage -File -Recurse|Measure-Object Length -Sum).Sum)
if($LASTEXITCODE -ne 0){throw 'Native database/dependencies/storage prerequisite failed; no maintenance started.'}
$receiptPath=Join-Path $run 'validation.json'
$reuseAccepted=$false
# One explicitly requested continuation of the exact reported successful native run.
# No arbitrary receipt import or re-dating of native evidence. A changed network,
# missing artifact, expired evidence or explicit client override triggers a fresh build.
if($ReuseReportedAcceptance -and !$ReferenceAPK -and !$DartDefinesFile -and !$env:CW_ANDROID_DART_DEFINES_FILE -and !$PreflightLock){
    $helper=Join-Path $stage 'scripts\postbuild_acceptance_m08.py'
    $previous=@(& $profile.Python -B $helper reuse --package $stage --run $run --selected $selectedIP --plan-hash $lanPlan.Hash)
    if($LASTEXITCODE -eq 0){
        Write-Host 'EXACT PRIOR NATIVE APK AND SOURCE ACCEPTANCE VERIFIED; rerunning engineering checks only.' -ForegroundColor Cyan
        $engineeringLog=Join-Path $run 'CampusWalk_Reuse_Engineering.txt'
        Push-Location -LiteralPath $stage
        $priorPreference=$ErrorActionPreference
        try{
            $ErrorActionPreference='Continue'
            & $profile.Python -B -m unittest discover -s (Join-Path $stage 'scripts') -p 'test_*.py' -v 2>&1 | ForEach-Object {if($_ -is [System.Management.Automation.ErrorRecord]){$_.Exception.Message}else{$_.ToString()}} | Tee-Object -FilePath $engineeringLog -ErrorAction Stop | ForEach-Object {Write-Host $_}
            $engineeringCode=$LASTEXITCODE
            Add-Content -LiteralPath $engineeringLog -Value "EXIT CODE: $engineeringCode" -ErrorAction Stop
            if($engineeringCode -ne 0){throw 'Updated engineering suite failed; no maintenance started.'}
        }finally{$ErrorActionPreference=$priorPreference;Pop-Location}
        # Recheck after engineering, including expiry and retained file hash.
        $previous=@(& $profile.Python -B $helper reuse --package $stage --run $run --selected $selectedIP --plan-hash $lanPlan.Hash)
        if($LASTEXITCODE -eq 0){
            $prior=($previous -join "`n")|ConvertFrom-Json
            $reuse=[ordered]@{schema=2;native_passed=$true;validated_epoch=$prior.validated_epoch;candidate_manifest_sha256=(Get-FileHash -LiteralPath (Join-Path $stage 'CANDIDATE_SOURCE_SHA256.json') -Algorithm SHA256).Hash.ToLowerInvariant();package_manifest_sha256=(Get-FileHash -LiteralPath (Join-Path $stage 'PACKAGE_CONTENT_SHA256.json') -Algorithm SHA256).Hash.ToLowerInvariant();archive_sha256=$ExpectedSHA256.ToLowerInvariant();target=$TargetRoot;local_ip=$selectedIP;lan_plan_sha256=$lanPlan.Hash;apk=$prior.apk;apk_sha256=$prior.apk_sha256;reused_owner_native_sha256=$prior.reused_owner_native_sha256;engineering_rechecked_epoch=[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()}
            $stream=[IO.File]::Open($receiptPath,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
            try{$bytes=[Text.UTF8Encoding]::new($false).GetBytes(($reuse|ConvertTo-Json));$stream.Write($bytes,0,$bytes.Length);$stream.Flush($true)}finally{$stream.Dispose()}
            $reuseAccepted=$true
        }
    }
    if(!$reuseAccepted){Write-Host ('Prior acceptance cannot safely be reused: '+($previous -join ' ')) -ForegroundColor Yellow;Write-Host 'Using fresh native validation and current LAN.' -ForegroundColor Yellow}
}
if($LostHistoryRecovery -and (Get-FileHash -LiteralPath $ReferenceAPK -Algorithm SHA256).Hash -ine $RecoveryReferenceSHA256){throw 'Recovery reference changed before native validation'}
if(!$reuseAccepted){& (Join-Path $PSScriptRoot 'Invoke-CampusWalk-M08.ps1') @opts -ValidationReceiptPath $receiptPath}
if($LostHistoryRecovery -and (Get-FileHash -LiteralPath $ReferenceAPK -Algorithm SHA256).Hash -ine $RecoveryReferenceSHA256){throw 'Recovery reference changed during native validation'}
$receipt=Get-Content -LiteralPath $receiptPath -Raw|ConvertFrom-Json
if($receipt.archive_sha256 -ine $ExpectedSHA256 -or $receipt.target -ne $TargetRoot -or (Get-FileHash -LiteralPath $receipt.apk -Algorithm SHA256).Hash -ine $receipt.apk_sha256){throw 'Validation receipt mismatch'}
Assert-CWLANAvailable $selectedIP
Assert-CWLANPlan $profile $run $lanPlan $receipt
Get-CWEffectiveR10Proof (Join-Path $run 'r10-database-proof.json')
# Assemble the release-gate receipt only from the exact native logs, database/legacy
# rehearsals, provider restore transcript and explicit owner attestation.
if(!$LocalSQLiteAcceptance){
    $PostgresRestoreEvidence=(Resolve-Path -LiteralPath $PostgresRestoreEvidence).Path
    $PostgresRestoreDirectory=Split-Path -Parent $PostgresRestoreEvidence
    $PostgresOutput=Join-Path $PostgresRestoreDirectory 'postgres-restore-output.txt'
    if(!(Test-Path -LiteralPath $PostgresOutput -PathType Leaf)){throw 'PostgreSQL restore output transcript missing.'}
    Copy-Item -LiteralPath $PostgresRestoreEvidence -Destination (Join-Path $run 'postgres-restore-evidence.json')
    Copy-Item -LiteralPath $PostgresOutput -Destination (Join-Path $run 'postgres-restore-output.txt')
}
$dbReport=Join-Path $dbRehearsal 'database-recovery-evidence.json'
$nativeLogs=@(Get-ChildItem -LiteralPath $run -File -Filter 'CampusWalk_05612A_Native_*.txt')
if($nativeLogs.Count -ne 1){throw 'Expected exactly one native acceptance transcript in the private run directory.'}
if($LostHistoryRecovery){
    & $profile.Python -B (Join-Path $stage 'handoff\verify_lost_history_r54.py') --native-log $nativeLogs[0].FullName --reference-sha256 $RecoveryReferenceSHA256 --candidate-sha256 $receipt.apk_sha256
    if($LASTEXITCODE -ne 0){throw 'R54 reference and candidate APK native comparison evidence mismatch; no workers paused.'}
}
$receiptArgs=@('-B',(Join-Path $stage 'scripts\native_readiness_receipt_m18.py'),'--package',$stage,'--run',$run,'--archive-sha256',($ExpectedSHA256.ToLowerInvariant()),'--target',$TargetRoot,'--native-log',$nativeLogs[0].FullName,'--validation',$receiptPath,'--database-report',$dbReport,'--legacy-report',$legacyReport,'--effective-db-proof',(Join-Path $run 'r10-database-preflight.json'),'--cutover-db-proof',(Join-Path $run 'r10-database-proof.json'),'--attested-by',$AttestedBy,'--attestation',$OwnerAttestation,'--scope',$scope,'--migration-report',(Join-Path $run 'm08-to-candidate-rehearsal.json'))
if(!$OwnerRiskLocal){$receiptArgs+=@('--m19-evidence',$M19EvidenceDirectory)}
if(!$LocalSQLiteAcceptance){$receiptArgs+=@('--postgres-evidence',(Join-Path $run 'postgres-restore-evidence.json'),'--postgres-backup',$PostgresEncryptedBackup)}
& $profile.Python @receiptArgs
if($LASTEXITCODE -ne 0){throw 'M18 native readiness receipt could not be assembled from verified evidence.'}
& $profile.Python -B $authority permit --package $stage --target $TargetRoot --run $run --archive-sha ($ExpectedSHA256.ToLowerInvariant()) --scope $scope
if($LASTEXITCODE -ne 0){throw 'Local authorization gate refused; no workers paused.'}
$LiveReleaseAuthorized=$true
if(!$LiveReleaseAuthorized){throw 'Local installation remains unauthorized.'}
$proofListener=Get-CWVerifiedServerListener $profile
if(!$proofListener){throw 'Verified listener disappeared before maintenance.'}
$proofRecord=Get-Content -LiteralPath (Join-Path $run 'r10-database-proof.json') -Raw|ConvertFrom-Json
if($proofListener.ProcessId -ne $proofRecord.listener_pid){throw 'Verified listener changed before maintenance.'}
if($OwnerRiskLocal){Write-Warning 'LOCAL INSTALLATION AUTHORIZED: TRUE (owner-risk acceptance after mandatory native checks; source/scanners not certified)'}else{Write-Host 'LOCAL INSTALLATION AUTHORIZED: TRUE (exact native receipt and pre-cutover checks)' -ForegroundColor Green}
Write-Host 'PRODUCTION AUTHORIZED: FALSE' -ForegroundColor Yellow
$guard=Join-Path $stage 'scripts\CampusWalk-WorkerGuard056y.ps1'
& $guard -Action Probe -ProjectRoot $TargetRoot -StatePath $state
function Invoke-CWCutoverNative([string[]]$Arguments) {
    $prior=$ErrorActionPreference
    try {
        $ErrorActionPreference='Continue'
        & $profile.Python @Arguments 2>&1 | ForEach-Object {
            if($_ -is [System.Management.Automation.ErrorRecord]){Write-Host $_.Exception.Message}else{Write-Host $_.ToString()}
        }
        return [int]$LASTEXITCODE
    } finally {$ErrorActionPreference=$prior}
}
function Set-CWCutoverPhase([string]$Phase) {
    $phaseArgs=@('-B',(Join-Path $stage 'scripts\cutover_recovery_m08.py'),'--target',$TargetRoot,'--state',$state,'--maintenance',(Join-Path $profile.Runtime 'maintenance.lock'),'--backup',$backup,'--phase',$Phase)
    if((Invoke-CWCutoverNative $phaseArgs) -ne 0){throw 'Durable cutover lifecycle journal update failed; retain maintenance state'}
}
Write-Host "PRIVATE CUTOVER RECOVERY DIRECTORY: $run" -ForegroundColor Cyan
$savedLock=Join-Path $run 'original-maintenance.json'
$workerEvidence=Join-Path $run 'worker-resume.json'
$completion=Join-Path $run 'installation-completion.json'
function Complete-CWCutover([string]$APKPath='',[string]$APKHash='') {
    $argsList=@('-B',(Join-Path $stage 'scripts\cutover_recovery_m08.py'),'--target',$TargetRoot,'--state',$state,'--maintenance',$savedLock,'--backup',$backup,'--finalize','--resume-evidence',$workerEvidence,'--receipt',$completion,'--archive-sha',$ExpectedSHA256.ToLowerInvariant())
    if($APKPath){$argsList+=@('--apk',$APKPath,'--apk-sha',$APKHash)}
    $nativeCode=Invoke-CWCutoverNative $argsList
    if($nativeCode -ne 0){throw 'Completion receipt failed; retain original evidence and inspect forward state. Never roll back a restarted database.'}
}
$stopped=$false
$stopAttempted=$false
$restored=$false
try {
    & $guard -Action Pause -ProjectRoot $TargetRoot -StatePath $state -TimeoutSeconds 900
    Copy-Item -LiteralPath (Join-Path $profile.Runtime 'maintenance.lock') -Destination $savedLock
    Assert-CWServerMaintenance $profile $state
    $currentListener=Get-CWVerifiedServerListener $profile
    if(!$currentListener -or $currentListener.ProcessId -ne $proofListener.ProcessId -or $currentListener.CreationDate -ne $proofListener.CreationDate){throw 'R10 listener changed during maintenance; no source mutation.'}
    Assert-CWLANAvailable $selectedIP
    Assert-CWLANPlan $profile $run $lanPlan $receipt
    $stopAttempted=$true
    $stopped=Stop-CWManagedServer $profile $state $proofListener
    if(!$stopped){throw 'Expected an active verified R10 server; retained guard for review'}
    $cutoverArgs=@('-B',(Join-Path $stage 'scripts\cutover_m08.py'),'--target',$TargetRoot,'--state',$state,'--maintenance',(Join-Path $profile.Runtime 'maintenance.lock'),'--backup',$backup,'--legacy-approval',$review,'--legacy-approval-sha256',($LegacyApprovalSHA256.ToLowerInvariant()))
    $nativeCode=Invoke-CWCutoverNative $cutoverArgs
    if($nativeCode -ne 0){
        $abortPath=Join-Path $run 'safe-precommit-abort.json'
        if(Test-Path -LiteralPath $abortPath -PathType Leaf){
            & $profile.Python -B (Join-Path $stage 'scripts\cutover_m08.py') --target $TargetRoot --state $state --maintenance (Join-Path $profile.Runtime 'maintenance.lock') --backup $backup --legacy-approval $review --legacy-approval-sha256 ($LegacyApprovalSHA256.ToLowerInvariant()) --verify-safe-abort
            if($LASTEXITCODE -ne 0){throw 'Precommit abort proof refused; retain maintenance state.'}
            Start-CWManagedServer $profile $state $run -LoopbackOnly|Out-Null
            & $guard -Action Resume -ProjectRoot $TargetRoot -StatePath $state -Outcome RollbackVerified -ResumeEvidencePath $workerEvidence
            $restored=$true
            throw 'Cutover failed before commit; original source, database and legacy inventory verified; R10 server and workers restored.'
        }
        $journalPath=Join-Path $backup 'transaction.json'
        if(Test-Path -LiteralPath $journalPath -PathType Leaf){
            $rolled=Get-Content -LiteralPath $journalPath -Raw|ConvertFrom-Json
            if($rolled.phase -eq 'rolled_back'){
                & $profile.Python -B (Join-Path $stage 'scripts\verify_target05612.py') $TargetRoot (Join-Path $stage 'BASELINE_SOURCE_SHA256.json')
                if($LASTEXITCODE -ne 0){throw 'Rollback source recheck failed'}
                Set-CWCutoverPhase baseline_restart_intent
                Start-CWManagedServer $profile $state $run -LoopbackOnly|Out-Null
                Set-CWCutoverPhase baseline_healthy
                Set-CWCutoverPhase baseline_worker_resume_intent
                & $guard -Action Resume -ProjectRoot $TargetRoot -StatePath $state -Outcome RollbackVerified -ResumeEvidencePath $workerEvidence
                $restored=$true
                Complete-CWCutover
                throw 'Cutover failed; verified rollback and server restoration completed.'
            }
        }
        throw 'Guarded cutover failed; preserve journal and backups'
    }
    $journal=Get-Content -LiteralPath (Join-Path $backup 'transaction.json') -Raw|ConvertFrom-Json
    if($journal.phase -ne 'committed'){throw 'Commit not verified'}
    Set-CWCutoverPhase candidate_restart_intent
    $profile=Set-CWCommittedLAN $profile $run $lanPlan $receipt $state
    Start-CWManagedServer $profile $state $run|Out-Null
    Confirm-CWCandidateDatabase $profile
    Set-CWCutoverPhase candidate_healthy
    Set-CWCutoverPhase candidate_worker_resume_intent
    & $guard -Action Resume -ProjectRoot $TargetRoot -StatePath $state -Outcome Success -ResumeEvidencePath $workerEvidence
    $restored=$true
    Assert-CWLANAvailable $selectedIP
    if(!(Test-CWManagedServerReadiness $selectedIP)){throw 'LAN readiness changed before APK delivery.'}
    if((Get-FileHash -LiteralPath $receipt.apk -Algorithm SHA256).Hash -ine $receipt.apk_sha256){throw 'Verified debug APK changed; no delivery'}
    $apk=Join-Path ([Environment]::GetFolderPath('Desktop')) ((Split-Path -Leaf $run)+'-debug.apk')
    & $profile.Python -B (Join-Path $stage 'scripts\publish_verified_apk_r22.py') --source $receipt.apk --destination $apk --sha256 $receipt.apk_sha256
    if($LASTEXITCODE -ne 0){throw 'Verified APK delivery refused; preserve forward recovery evidence.'}
    Complete-CWCutover $apk $receipt.apk_sha256
    # Optional private AI is a forward-only post-completion operation. Its
    # failure cannot turn a successful database/source cutover into a rollback.
    try {
        $aiResult=@(& (Join-Path $stage 'scripts\Invoke-CampusWalk-ManagedAI-R130.ps1') -Python $profile.Python -Package $stage -Run $run -Target $TargetRoot -ArchiveSHA256 $ExpectedSHA256)
        $aiResult | Set-Content -LiteralPath (Join-Path $run 'private-ai-result-r130.json') -Encoding UTF8
        Write-Host ('PRIVATE AI: '+($aiResult -join ' '))
    } catch {
        Write-Warning 'Private AI not accepted; application cutover remains complete. Inspect private AI evidence and retry only the AI workflow.'
        '{"status":"rejected","live_activation_observed":false}' | Set-Content -LiteralPath (Join-Path $run 'private-ai-result-r130.json') -Encoding UTF8
    }
    Write-Host "LIVE INSTALLATION COMPLETED: 056.12A. Verified source/database commit, backend health and worker restoration; debug APK: $apk. Physical device acceptance still required." -ForegroundColor Green
    Write-Host "INSTALLATION RECEIPT: $completion" -ForegroundColor Green
} catch {
    if(!$stopAttempted -and !$restored){
        try{
            $unchanged=Get-CWVerifiedServerListener $profile
            if(!$unchanged -or $unchanged.ProcessId -ne $proofListener.ProcessId -or $unchanged.CreationDate -ne $proofListener.CreationDate -or !(Test-CWManagedServerReadiness '127.0.0.1')){throw 'Original backend not verified.'}
            & $profile.Python -B (Join-Path $stage 'scripts\verify_target05612.py') $TargetRoot (Join-Path $stage 'BASELINE_SOURCE_SHA256.json') --installed --validation-inventory
            if($LASTEXITCODE -ne 0){throw 'Original source not verified.'}
            & $guard -Action Resume -ProjectRoot $TargetRoot -StatePath $state -Outcome RollbackVerified -ResumeEvidencePath $workerEvidence
            $restored=$true
        }catch{Write-Warning 'Automatic pre-stop restoration could not be verified; preserve evidence.'}
    }
    # No blind rollback after releasing the exclusive handle: a restarted server may have written new data.
    if(!$restored){Write-Warning "Cutover incomplete. Retain maintenance lock and journal: $run. No APK delivery or worker restart on ambiguous state."}
    throw
}
