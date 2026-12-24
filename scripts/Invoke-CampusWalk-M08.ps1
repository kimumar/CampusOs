[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Archive,
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Fa-f0-9]{64}$')][string]$ExpectedSHA256,
    [string]$TargetRoot='', [string]$ReferenceAPK='', [string]$ReferenceEvidence='', [string]$LocalIP='', [string]$AutoLanPreviousIP='', [string]$AutoLanPlanSHA256='', [string]$DartDefinesFile='',
    [ValidateRange(30,900)][int]$WorkerTimeoutSeconds=300, [string]$ValidationReceiptPath='', [string]$PythonPath='', [string]$PreflightLock='', [string]$PreflightLockSHA256='', [string]$EvidenceDirectory=''
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
# Execute this wrapper only from a separately SHA-256 verified trusted release.
# The validation runner may modify its staging tree, never the original archive.
$Archive=(Resolve-Path -LiteralPath $Archive).Path
if ((Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash -ine $ExpectedSHA256) { throw 'Archive fingerprint mismatch.' }
$python=if($PythonPath){(Resolve-Path -LiteralPath $PythonPath).Path}else{$null}
if ($TargetRoot -and !$python) {
    $TargetRoot=(Resolve-Path -LiteralPath $TargetRoot).Path
    foreach ($relative in @('backend\.venv\Scripts\python.exe','.venv\Scripts\python.exe','venv\Scripts\python.exe')) {
        $probe=Join-Path $TargetRoot $relative
        if (Test-Path -LiteralPath $probe -PathType Leaf) { $python=$probe; break }
    }
}
if (!$python) { $python=(Get-Command python -CommandType Application -ErrorAction Stop).Source }
$workspace=Join-Path $env:LOCALAPPDATA 'CampusWalk-M08-Validation'
New-Item -ItemType Directory -Path $workspace -Force | Out-Null
$stage=Join-Path $workspace ([guid]::NewGuid().ToString('N'))
& $python -B (Join-Path $PSScriptRoot 'stage_m08.py') --archive $Archive --sha256 $ExpectedSHA256 --destination $stage
if ($LASTEXITCODE -ne 0) { throw 'Pinned archive staging failed. Live project unchanged.' }
$runner=Join-Path $stage 'scripts\Install-CampusWalk-05611B.ps1'
# Execute in an isolated PowerShell process. No inherited interactive prompts.
$exe=Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$argsList=@('-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',$runner,'-ValidateOnly','-WorkerTimeoutSeconds',"$WorkerTimeoutSeconds")
if ($TargetRoot) { $argsList+=@('-TargetRoot',$TargetRoot) }
if ($PythonPath) { $argsList+=@('-PythonPath',$python) }
if ($PreflightLock) { $argsList+=@('-PreflightLock',$PreflightLock,'-PreflightLockSHA256',$PreflightLockSHA256) }
if ($EvidenceDirectory) { $argsList+=@('-EvidenceDirectory',$EvidenceDirectory) }
if ($ReferenceAPK) { $argsList+=@('-ReferenceAPK',$ReferenceAPK) }
if ($ReferenceEvidence) { $argsList+=@('-ReferenceEvidence',$ReferenceEvidence) }
if ($LocalIP) { $argsList+=@('-LocalIP',$LocalIP) }
if ($AutoLanPreviousIP) { $argsList+=@('-AutoLanPreviousIP',$AutoLanPreviousIP) }
if ($DartDefinesFile) { $argsList+=@('-DartDefinesFile',$DartDefinesFile) }
Write-Host "Isolated validation workspace: $stage"
& $exe @argsList
if ($LASTEXITCODE -ne 0) { throw "056.12A validation failed; workspace retained at $stage. Review native logs. Do not bypass release gates." }
if ($ValidationReceiptPath) {
    if(Test-Path -LiteralPath $ValidationReceiptPath){throw 'Validation receipt already exists'}
    # Verify against the independently staged immutable package, never against
    # a mutable manifest as its own authority. Only four exact Flutter outputs
    # may regenerate; canonical live files are always installed from the pristine ZIP.
    $postbuild=@(& $python -B (Join-Path $PSScriptRoot 'postbuild_acceptance_m08.py') fresh --package (Split-Path -Parent $PSScriptRoot) --stage $stage)
    if($LASTEXITCODE -ne 0){throw 'Post-build source verification failed; retain stage and report.'}
    Write-Host ('POST-BUILD GENERATED FILE EVIDENCE: '+($postbuild -join ' ')) -ForegroundColor Green
    $apk=Join-Path $stage 'mobile\build\app\outputs\flutter-apk\app-debug.apk'
    if(!(Test-Path -LiteralPath $apk -PathType Leaf)){throw 'Validated APK missing'}
    $r=[ordered]@{schema=2;native_passed=$true;validated_epoch=[DateTimeOffset]::UtcNow.ToUnixTimeSeconds();candidate_manifest_sha256=(Get-FileHash -LiteralPath (Join-Path $stage 'CANDIDATE_SOURCE_SHA256.json') -Algorithm SHA256).Hash.ToLowerInvariant();package_manifest_sha256=(Get-FileHash -LiteralPath (Join-Path $stage 'PACKAGE_CONTENT_SHA256.json') -Algorithm SHA256).Hash.ToLowerInvariant();archive_sha256=$ExpectedSHA256.ToLowerInvariant();target=$TargetRoot;local_ip=$LocalIP;lan_plan_sha256=$AutoLanPlanSHA256;apk=$apk;apk_sha256=(Get-FileHash -LiteralPath $apk -Algorithm SHA256).Hash.ToLowerInvariant()}
    [IO.File]::WriteAllText($ValidationReceiptPath,($r|ConvertTo-Json),[Text.UTF8Encoding]::new($false))
}
# A receipt references the built APK; retain that stage for the gated cutover.
# Ordinary successful validations need no build workspace. Logs/lock evidence already live on Desktop.
if (!$ValidationReceiptPath) {
    & $python -B (Join-Path $PSScriptRoot 'cleanup_validation_m08.py') --workspace $workspace --stage $stage
    if ($LASTEXITCODE -ne 0) { throw "Validation passed but workspace cleanup failed; retained path: $stage" }
}
Write-Host '056.12A isolated validation passed. No live installation or production authorization. Original ZIP retained unchanged.' 
