[CmdletBinding()]
param(
    [string]$TargetRoot = '',
    [string]$ReferenceAPK = '',
    [string]$ReferenceEvidence = '',
    [string]$LocalIP = '',
    [string]$AutoLanPreviousIP = '',
    [string]$DartDefinesFile = '',
    [string]$PythonPath = '',
    [switch]$ProbeDependencies,
    [string]$PreflightLock = '',
    [string]$PreflightLockSHA256 = '',
    [string]$EvidenceDirectory = '',
    [switch]$ValidateOnly,
    [switch]$ProfileOnly,
    [ValidateRange(30,900)][int]$WorkerTimeoutSeconds = 300
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# M01 candidate includes schema changes. Never invoke historical live integration.
if (!$ValidateOnly -and !$ProfileOnly) { throw '056.12A validation candidate only. Live migration and installation are not authorized.' }

$PackageRoot = (Resolve-Path -LiteralPath (Split-Path -Parent $PSScriptRoot)).Path
if ([string]::IsNullOrWhiteSpace($TargetRoot)) {
    $searchRoots = @([Environment]::GetFolderPath('Desktop'), (Join-Path $env:USERPROFILE 'Documents')) | Where-Object { $_ -and (Test-Path -LiteralPath $_) }
    $candidates = @()
    foreach ($base in $searchRoots) {
        $candidates += Get-ChildItem -LiteralPath $base -Directory -ErrorAction SilentlyContinue | Where-Object {
            $_.FullName -ne $PackageRoot -and $_.Name -match '^(CampusOS|CampusOs|CampusWalk|Campus Walk)$' -and
            (Test-Path -LiteralPath (Join-Path $_.FullName 'backend\manage.py')) -and
            (Test-Path -LiteralPath (Join-Path $_.FullName 'mobile\pubspec.yaml')) -and
            (Test-Path -LiteralPath (Join-Path $_.FullName 'scripts'))
        }
    }
    $candidates = @($candidates | Sort-Object FullName -Unique)
    if ($candidates.Count -ne 1) {
        $found = ($candidates | ForEach-Object { $_.FullName }) -join '; '
        throw "Expected exactly one existing Campus Walk repository in Desktop/Documents. Found: $found. No files have been changed."
    }
    $TargetRoot = $candidates[0].FullName
}
$TargetRoot = (Resolve-Path -LiteralPath $TargetRoot).Path
$Backend = Join-Path $TargetRoot 'backend'
$Mobile = Join-Path $TargetRoot 'mobile'
$PackageBackend = Join-Path $PackageRoot 'backend'
$PackageMobile = Join-Path $PackageRoot 'mobile'
$Guard = Join-Path $PSScriptRoot 'CampusWalk-WorkerGuard056y.ps1'
$ApkCheck = Join-Path $PSScriptRoot 'apk_upgrade_check056.py'
$FullBaselineManifest = Join-Path $PackageRoot 'BASELINE_SOURCE_SHA256.json'
$Preflight = Join-Path $PSScriptRoot 'mobile_preflight056.py'
$StaticWorkerTest = Join-Path $PSScriptRoot 'test_worker_guard_contract056y.py'
$PauseHelper = Join-Path $PSScriptRoot 'worker_pause_request056y.py'
$SqliteBackup = Join-Path $PSScriptRoot 'backup_sqlite056y.py'
$RunId = [guid]::NewGuid().ToString('N')
$Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$LogDirectory = if ($EvidenceDirectory) { (Resolve-Path -LiteralPath $EvidenceDirectory).Path } else { [Environment]::GetFolderPath('Desktop') }
$LogPath = Join-Path $LogDirectory "CampusWalk_05612A_Validation_${Stamp}_$RunId.txt"
$NativeLogPath = Join-Path $LogDirectory "CampusWalk_05612A_Native_${Stamp}_$RunId.txt"
# Transcript alone misses native stdout/stderr in Windows PowerShell 5.1.
# Use a separate explicit log, initialized as UTF-16 for Tee-Object compatibility.
'Campus Walk isolated validation and build subprocess output' | Set-Content -LiteralPath $NativeLogPath -Encoding Unicode
$TranscriptStarted = $false
try { Start-Transcript -Path $LogPath -Force | Out-Null; $TranscriptStarted = $true } catch { }
$StatePath = Join-Path (Join-Path $env:LOCALAPPDATA 'CampusWalk-InstallGuard') "$RunId.json"
$BackupRoot = Join-Path ([Environment]::GetFolderPath('Desktop')) "CampusWalk_05612A_Backup_${Stamp}_$RunId"
$BackupZip = "$BackupRoot.zip"
$CandidateDir = Join-Path $PackageRoot 'release-output'
$CandidateAPK = Join-Path $CandidateDir 'CampusWalk-05612A-validation-debug.apk'
$Applied = New-Object System.Collections.Generic.List[object]
$ValidationFailures = New-Object System.Collections.Generic.List[string]
$Paused = $false
$Resumed = $false
$ResumeAttempted = $false
$BackupReady = $false
$CandidateReady = $false
$DesktopApk = $null
$EnvironmentSnapshot = @{}
# Preserve the complete set of application-specific environment values; tests must not inherit live credentials or strict rollout flags.
$EnvironmentKeys = @('DJANGO_SETTINGS_MODULE','DJANGO_DEBUG','DJANGO_SECRET_KEY','DJANGO_ALLOWED_HOSTS','DATABASE_URL','CWIC_CANDIDATE_ENABLED','CW_TRUST_ENABLED','CW_TRUST_REQUIRED','CW_INTEGRITY_REQUIRED','CW_ANDROID_HARDWARE_REQUIRED','CW_OWNER_MFA_REQUIRED','CW_REQUEST_PROOF_REQUIRED','CW_SUBSCRIPTION_STRICT','EMAIL_BACKEND','CW_STATE_DIR','CW_MEDIA_ROOT','CW_STATIC_ROOT','CAMPUSOS_TEST_EMAIL_FALLBACK','PYTHONDONTWRITEBYTECODE')
# Preserve only OS/runtime essentials during Django validation; unknown future provider keys are excluded too.
$TestEnvironmentPattern = '^(?:PATH|SYSTEMROOT|WINDIR|COMSPEC|PATHEXT|TEMP|TMP|TMPDIR|USERPROFILE|HOME|LOCALAPPDATA|APPDATA|PROGRAMDATA|SYSTEMDRIVE|HOMEDRIVE|HOMEPATH|LANG|LC_ALL|TZ|NUMBER_OF_PROCESSORS|PROCESSOR_ARCHITECTURE|OS)$'

function Get-Sha256([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Invoke-Checked([string]$Executable, [string[]]$Arguments, [string]$WorkingDirectory, [string]$Label) {
    Write-Host "`n=== $Label ===" -ForegroundColor Cyan
    Add-Content -LiteralPath $NativeLogPath -Value "`n=== $Label ===" -Encoding Unicode
    Push-Location -LiteralPath $WorkingDirectory
    $previousPreference = $ErrorActionPreference
    try {
        # PowerShell 5.1 wraps native stderr as ErrorRecord; capture it as text
        # without treating routine stderr as a terminating PowerShell error.
        $ErrorActionPreference = 'Continue'
        & $Executable @Arguments 2>&1 | ForEach-Object { if ($_ -is [System.Management.Automation.ErrorRecord]) { $_.Exception.Message } else { $_.ToString() } } |
            Tee-Object -FilePath $NativeLogPath -Append -ErrorAction Stop |
            ForEach-Object { Write-Host $_ }
        $code = $LASTEXITCODE
        Add-Content -LiteralPath $NativeLogPath -Value "EXIT CODE: $code" -Encoding Unicode -ErrorAction Stop
        if ($code -ne 0) { throw "$Label failed with exit code $code. Native output: $NativeLogPath" }
    }
    finally { $ErrorActionPreference = $previousPreference; Pop-Location }
}

# Independent candidate validation stages report all failures in one run.
# A failure still blocks every live mutation and APK delivery.
function Invoke-Validation([string]$Executable, [string[]]$Arguments, [string]$WorkingDirectory, [string]$Label) {
    try { Invoke-Checked $Executable $Arguments $WorkingDirectory $Label }
    catch {
        $ValidationFailures.Add($Label)
        Write-Warning ("Validation failed: $Label. Details: $NativeLogPath")
        Add-Content -LiteralPath $NativeLogPath -Value ("VALIDATION FAILED: $Label") -Encoding Unicode
    }
}

function Save-Environment {
    $script:EnvironmentKeys = @($EnvironmentKeys + @(Get-ChildItem Env: | Where-Object { $_.Name -notmatch $TestEnvironmentPattern } | ForEach-Object { $_.Name }) | Sort-Object -Unique)
    foreach ($key in $EnvironmentKeys) {
        $EnvironmentSnapshot[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
    }
}

function Set-TestEnvironment([string]$TestDatabasePath) {
    foreach ($key in $EnvironmentKeys) { [Environment]::SetEnvironmentVariable($key, $null, 'Process') }
    $db = (& $python -I -B (Join-Path $PSScriptRoot 'isolated_db_url_r22.py') $TestDatabasePath | Out-String).Trim()
    if($LASTEXITCODE -ne 0 -or !$db.StartsWith('sqlite:///')){throw 'Isolated SQLite URL construction failed'}
    $env:DJANGO_SETTINGS_MODULE = 'config.settings'
    $env:DJANGO_DEBUG = '1'
    $env:DJANGO_SECRET_KEY = 'campus-walk-isolated-synthetic-testing-only-05611b'
    $env:DJANGO_ALLOWED_HOSTS = '127.0.0.1,localhost'
    $env:DATABASE_URL = $db
    $env:CWIC_CANDIDATE_ENABLED = '1'
    $env:CW_TRUST_ENABLED = '0'
    $env:CW_TRUST_REQUIRED = '0'
    $env:CW_INTEGRITY_REQUIRED = '0'
    $env:CW_ANDROID_HARDWARE_REQUIRED = '0'
    $env:CW_OWNER_MFA_REQUIRED = '0'
    $env:CW_REQUEST_PROOF_REQUIRED = '0'
    $env:CW_SUBSCRIPTION_STRICT = '0'
    $env:EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
    $env:CW_STATE_DIR = Join-Path $testDbDirectory 'state'
    $env:CW_MEDIA_ROOT = Join-Path $testDbDirectory 'media'
    $env:CW_STATIC_ROOT = Join-Path $testDbDirectory 'static'
    $env:PYTHONDONTWRITEBYTECODE = '1'
}

function Restore-Environment {
    foreach ($key in $EnvironmentKeys) {
        [Environment]::SetEnvironmentVariable($key, $EnvironmentSnapshot[$key], 'Process')
    }
}

function Find-Python {
    $candidates = @(
        (Join-Path $TargetRoot '.venv\Scripts\python.exe'),
        (Join-Path $Backend '.venv\Scripts\python.exe'),
        (Join-Path $TargetRoot 'venv\Scripts\python.exe')
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
    }
    if ($env:LOCALAPPDATA) {
        $recoveries = Get-ChildItem -LiteralPath $env:LOCALAPPDATA -Directory -Filter 'CampusWalk-Recovery-*' -ErrorAction SilentlyContinue | Sort-Object LastWriteTimeUtc -Descending
        foreach ($recovery in $recoveries) {
            $candidate = Join-Path $recovery.FullName 'venv\Scripts\python.exe'
            if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
        }
    }
    $command = Get-Command python -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    throw 'Python environment not found. No files have been changed.'
}

function Find-Flutter {
    $known = 'C:\src\flutter\bin\flutter.bat'
    if (Test-Path -LiteralPath $known -PathType Leaf) { return $known }
    $command = Get-Command flutter -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    throw 'Flutter SDK not found. No files have been changed.'
}

function Find-AndroidTools {
    # Never index a pipeline result that may be a scalar string (e.g. C:\Android\Sdk -> C).
    $sdkCandidates = @($env:ANDROID_SDK_ROOT, $env:ANDROID_HOME)
    if ($env:LOCALAPPDATA) { $sdkCandidates += (Join-Path $env:LOCALAPPDATA 'Android\Sdk') }
    $sdk = $null
    $tools = $null
    foreach ($candidate in $sdkCandidates) {
        if ([string]::IsNullOrWhiteSpace([string]$candidate)) { continue }
        $candidate = ([string]$candidate).Trim().Trim('"')
        if ($candidate -notmatch '^(?:[A-Za-z]:[\\/]|\\\\)') { continue }
        if (!(Test-Path -LiteralPath $candidate -PathType Container)) { continue }
        $resolved = (Resolve-Path -LiteralPath $candidate).Path
        $buildToolsDir = Join-Path $resolved 'build-tools'
        if (!(Test-Path -LiteralPath $buildToolsDir -PathType Container)) { continue }
        $selected = Get-ChildItem -LiteralPath $buildToolsDir -Directory | Where-Object {
            $_.Name -match '^\d+\.\d+\.\d+$' -and
            (Test-Path -LiteralPath (Join-Path $_.FullName 'aapt.exe') -PathType Leaf) -and
            (Test-Path -LiteralPath (Join-Path $_.FullName 'lib\apksigner.jar') -PathType Leaf)
        } | Sort-Object { [version]$_.Name } -Descending | Select-Object -First 1
        if ($selected) { $sdk = $resolved; $tools = $selected; break }
    }
    if (!$sdk -or !$tools) { throw 'No usable Android SDK found in ANDROID_SDK_ROOT, ANDROID_HOME or LOCALAPPDATA. Required: build-tools containing aapt.exe and lib\apksigner.jar. No live files have been changed.' }
    Write-Host "Android SDK: $sdk"
    Write-Host "Android build-tools: $($tools.FullName)"
    $javaCandidates = @()
    if ($env:JAVA_HOME) { $javaCandidates += Join-Path $env:JAVA_HOME 'bin\java.exe' }
    if ($env:ProgramFiles) { $javaCandidates += Join-Path $env:ProgramFiles 'Android\Android Studio\jbr\bin\java.exe' }
    $javaCandidates = @($javaCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf })
    if ($javaCandidates) { $java = $javaCandidates[0] }
    else {
        $javaCommand = Get-Command java -ErrorAction SilentlyContinue
        if (!$javaCommand) { throw 'Java runtime not found. No files have been changed.' }
        $java = $javaCommand.Source
    }
    return [pscustomobject]@{ Sdk=$sdk; BuildTools=$tools.FullName; Java=$java }
}

function Find-ReferenceApk {
    if ($ReferenceAPK) {
        if (!(Test-Path -LiteralPath $ReferenceAPK -PathType Leaf)) { throw "Reference APK not found: $ReferenceAPK" }
        return (Resolve-Path -LiteralPath $ReferenceAPK).Path
    }
    $known = Join-Path $Mobile 'build\app\outputs\flutter-apk\app-debug.apk'
    if (Test-Path -LiteralPath $known -PathType Leaf) { return $known }
    $roots = @([Environment]::GetFolderPath('Desktop'), (Join-Path $env:USERPROFILE 'Downloads')) | Where-Object { Test-Path -LiteralPath $_ }
    $found = @()
    foreach ($root in $roots) {
        $found += Get-ChildItem -LiteralPath $root -File -Filter '*.apk' -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match '(?i)(campus.?walk|app-debug)' }
    }
    if (!$found) { throw 'No existing Campus Walk APK found for signing/version compatibility verification. No files have been changed.' }
    return ($found | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1).FullName
}

function Select-LocalIPv4 {
    if ($LocalIP) {
        if ($LocalIP -notmatch '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)') { throw 'The supplied LAN IP must be a private IPv4 address.' }
        return $LocalIP
    }
    $route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction Stop | Sort-Object RouteMetric | Select-Object -First 1
    if (!$route) { throw 'No active default network route found.' }
    $ips = @(Get-NetIPAddress -InterfaceIndex $route.InterfaceIndex -AddressFamily IPv4 -AddressState Preferred -ErrorAction Stop |
        Where-Object { !$_.SkipAsSource -and $_.IPAddress -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' })
    if ($ips.Count -ne 1) { throw 'Could not select one unambiguous phone-facing private IPv4 address. Supply -LocalIP; no files have been changed.' }
    return $ips[0].IPAddress
}

function Verify-Package {
    $manifestPath = Join-Path $PackageRoot 'PACKAGE_CONTENT_SHA256.json'
    if (!(Test-Path -LiteralPath $manifestPath -PathType Leaf)) { throw 'Package SHA-256 manifest is missing.' }
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    $count = 0
    foreach ($entry in $manifest.PSObject.Properties) {
        $relative = [string]$entry.Name
        if ([IO.Path]::IsPathRooted($relative) -or $relative -match '(^|[\\/])\.\.([\\/]|$)' -or $relative.Contains(':')) { throw "Unsafe package path: $relative" }
        $file = Join-Path $PackageRoot ($relative.Replace('/','\'))
        if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "Package file missing: $relative" }
        if ((Get-Sha256 $file) -ne ([string]$entry.Value).ToLowerInvariant()) { throw "Package file hash mismatch: $relative" }
        $count++
    }
    Write-Host "PASS: $count package file hashes." -ForegroundColor Green
}

function Verify-FullSourceBaseline {
    if (!(Test-Path -LiteralPath $FullBaselineManifest -PathType Leaf)) { throw 'Full source baseline manifest is missing.' }
    $baseline = Get-Content -LiteralPath $FullBaselineManifest -Raw | ConvertFrom-Json
    $verified = 0
    $baselineFailures = New-Object System.Collections.Generic.List[string]
    foreach ($entry in $baseline.PSObject.Properties) {
        $relative = [string]$entry.Name
        if ([IO.Path]::IsPathRooted($relative) -or $relative -match '(^|[\\/])\.\.([\\/]|$)' -or $relative.Contains(':')) { throw "Unsafe baseline path: $relative" }
        $target = Join-Path $TargetRoot ($relative.Replace('/','\'))
        if ($relative -in @('SHA256_MANIFEST.txt','SOURCE_INFO.txt')) { throw "Invalid baseline manifest: collection-only metadata listed: $relative" }
        if (!(Test-Path -LiteralPath $target -PathType Leaf)) { $baselineFailures.Add("Missing: $relative"); continue }
        if ((Get-Sha256 $target) -ne ([string]$entry.Value).ToLowerInvariant()) { $baselineFailures.Add("Changed: $relative"); continue }
        $verified++
    }
    if ($baselineFailures.Count -gt 0) {
        foreach ($problem in $baselineFailures) { Write-Host $problem -ForegroundColor Red }
        throw "Baseline verification failed for $($baselineFailures.Count) source file(s). No live source changes have been made."
    }
    Write-Host "PASS: $verified complete source baseline fingerprints." -ForegroundColor Green
}

function Read-PatchManifest {
    $path = Join-Path $PackageRoot 'PATCH_MANIFEST.json'
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw 'Patch manifest missing.' }
    $manifest = Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
    if ($manifest.version -ne 1 -or !$manifest.files) { throw 'Unsupported or empty patch manifest.' }
    return @($manifest.files)
}

function Verify-PatchCandidateAndBaseline([object[]]$PatchFiles) {
    foreach ($item in $PatchFiles) {
        $relative = [string]$item.path
        if ([IO.Path]::IsPathRooted($relative) -or $relative -match '(^|[\\/])\.\.([\\/]|$)' -or $relative.Contains(':')) { throw "Unsafe patch path: $relative" }
        $source = Join-Path $PackageRoot ($relative.Replace('/','\'))
        $target = Join-Path $TargetRoot ($relative.Replace('/','\'))
        if (!(Test-Path -LiteralPath $source -PathType Leaf)) { throw "Patch source missing: $relative" }
        if ((Get-Sha256 $source) -ne ([string]$item.candidate_sha256).ToLowerInvariant()) { throw "Patch source hash mismatch: $relative" }
        if ($item.action -eq 'add' -and (Test-Path -LiteralPath $target)) {
            # Isolated validation only. The strict Python inventory scan must have
            # passed first. Match reviewed historical bytes or the exact candidate;
            # never adopt, modify or delete an existing deployment file.
            if (!$ValidateOnly -and !$ProfileOnly) { throw "Unexpected candidate addition already exists: $relative" }
            $policy = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'reviewed_legacy_inventory05612.json') -Raw | ConvertFrom-Json
            $entry = $policy.historical_addition_hashes.PSObject.Properties[$relative]
            if (!$entry -or !(Test-Path -LiteralPath $target -PathType Leaf)) { throw "Unreviewed candidate addition collision: $relative" }
            $targetHash = Get-Sha256 $target
            if ($targetHash -ne ([string]$item.candidate_sha256).ToLowerInvariant() -and $targetHash -notin @($entry.Value)) {
                # Record exact observed local conflicts only; the Python inventory
                # check already validated the policy. Do not execute/copy these files.
                $observed = $policy.PSObject.Properties['observed_local_addition_hashes_validation_only']
                $localEntry = $null
                if ($observed -and $relative -cin @('deploy048/.env.production.example','deploy048/deploy.sh')) {
                    $localEntry = $observed.Value.PSObject.Properties[$relative]
                }
                if (!$localEntry -or $targetHash -ne ([string]$localEntry.Value)) { throw "Legacy addition hash conflict: $relative" }
                Write-Warning "Observed local conflict retained unchanged; isolated validation only, live reconciliation required: $relative"
            } else {
                Write-Warning "Existing verified legacy addition retained for isolated validation only: $relative"
            }
            continue
        }
        if (Test-Path -LiteralPath $target -PathType Leaf) {
            $targetHash = Get-Sha256 $target
            if ($targetHash -ne ([string]$item.baseline_sha256).ToLowerInvariant() -and $targetHash -ne ([string]$item.candidate_sha256).ToLowerInvariant()) {
                throw "Target source changed since the supplied baseline: $relative. No files have been changed."
            }
        }
        elseif ($item.action -eq 'replace') { throw "Required target file is missing: $relative" }
    }
    Write-Host "PASS: $($PatchFiles.Count) patch source/target fingerprints." -ForegroundColor Green
}

function Create-Backup([object[]]$PatchFiles) {
    New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
    $fileRoot = Join-Path $BackupRoot 'files'
    foreach ($item in $PatchFiles) {
        $relative = [string]$item.path
        $target = Join-Path $TargetRoot ($relative.Replace('/','\'))
        if (Test-Path -LiteralPath $target -PathType Leaf) {
            $destination = Join-Path $fileRoot ($relative.Replace('/','\'))
            New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force | Out-Null
            Copy-Item -LiteralPath $target -Destination $destination -Force
        }
    }
    # This patch has no database schema migrations. Back up local SQLite files if present; remote databases are never copied or mutated.
    $dbRoot = Join-Path $BackupRoot 'database'
    $dbFiles = @()
    if (!$env:DATABASE_URL -or $env:DATABASE_URL -match '(?i)^sqlite:') {
        $dbFiles += Get-ChildItem -LiteralPath $Backend -File -ErrorAction SilentlyContinue | Where-Object { $_.Extension -in @('.sqlite3','.db') }
    }
    if ($dbFiles) {
        New-Item -ItemType Directory -Path $dbRoot -Force | Out-Null
        foreach ($db in $dbFiles) {
            $destination = Join-Path $dbRoot $db.Name
            & $python $SqliteBackup --source $db.FullName --destination $destination
            if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $destination -PathType Leaf)) { throw "Consistent SQLite backup failed: $($db.Name)" }
        }
    }
    if (Test-Path -LiteralPath $StatePath -PathType Leaf) {
        Copy-Item -LiteralPath $StatePath -Destination (Join-Path $BackupRoot 'worker_state_before_install.json') -Force
    }
    $backupInfo = [ordered]@{
        release='056.11B'; created_at=(Get-Date).ToUniversalTime().ToString('o')
        target_root=$TargetRoot; database_backup_files=@($dbFiles | ForEach-Object { $_.Name })
        note='No database migrations are included in this release; database files are backed up for recovery reference.'
    }
    $backupInfo | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $BackupRoot 'BACKUP_INFO.json') -Encoding UTF8
    Compress-Archive -Path (Join-Path $BackupRoot '*') -DestinationPath $BackupZip -CompressionLevel Optimal -Force
    $script:BackupReady = $true
}

function Apply-Patch([object[]]$PatchFiles) {
    foreach ($item in $PatchFiles) {
        $relative = [string]$item.path
        $source = Join-Path $PackageRoot ($relative.Replace('/','\'))
        $target = Join-Path $TargetRoot ($relative.Replace('/','\'))
        $current = if (Test-Path -LiteralPath $target -PathType Leaf) { Get-Sha256 $target } else { '' }
        if ($current -eq ([string]$item.candidate_sha256).ToLowerInvariant()) { continue }
        New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
        $Applied.Add($item)
        Copy-Item -LiteralPath $source -Destination $target -Force
        if ((Get-Sha256 $target) -ne ([string]$item.candidate_sha256).ToLowerInvariant()) { throw "Installed file failed SHA-256 verification: $relative" }
    }
}

function Rollback-Patch([object[]]$PatchFiles) {
    $ok = $true
    foreach ($item in @($PatchFiles)) {
        $relative = [string]$item.path
        $target = Join-Path $TargetRoot ($relative.Replace('/','\'))
        $backup = Join-Path (Join-Path $BackupRoot 'files') ($relative.Replace('/','\'))
        try {
            if ($item.action -eq 'add' -and !(Test-Path -LiteralPath $backup)) {
                if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Force }
            }
            elseif (Test-Path -LiteralPath $backup -PathType Leaf) {
                Copy-Item -LiteralPath $backup -Destination $target -Force
                if ((Get-Sha256 $target) -ne ([string]$item.baseline_sha256).ToLowerInvariant()) { throw "Rollback hash mismatch: $relative" }
            }
            else { throw "Backup missing for: $relative" }
        }
        catch { Write-Warning ("Rollback failed for ${relative}: " + $_.Exception.Message); $ok = $false }
    }
    return $ok
}

Write-Host "`n=== CAMPUS WALK 056.12A-M08 CUMULATIVE VALIDATION ===" -ForegroundColor Cyan
Write-Host "Package: $PackageRoot"
Write-Host "Target:  $TargetRoot"
Write-Host "Native command report: $NativeLogPath"

$patchFiles = @()
$testDbParent = if ($EvidenceDirectory) { $LogDirectory } else { $env:LOCALAPPDATA }
$testDbDirectory = Join-Path $testDbParent "CampusWalk-05612A-TestDB-$RunId"
$testDbPath = Join-Path $testDbDirectory 'ci.sqlite3'
$python = $null
$flutter = $null
$android = $null
$reference = $null
$buildNumber = 0
$apiUrl = ''
$testEnvironmentSaved = $false
$androidEnvironmentSnapshot = @{}

try {
    if (!(Test-Path -LiteralPath (Join-Path $Backend 'manage.py') -PathType Leaf) -or !(Test-Path -LiteralPath (Join-Path $Mobile 'pubspec.yaml') -PathType Leaf) -or !(Test-Path -LiteralPath (Join-Path $TargetRoot 'scripts') -PathType Container)) {
        throw 'Target is not the complete Campus Walk project root.'
    }
    if (!(Test-Path -LiteralPath $Guard -PathType Leaf) -or !(Test-Path -LiteralPath $PauseHelper -PathType Leaf)) { throw 'Worker guard package is incomplete.' }

    Verify-Package
    Verify-FullSourceBaseline
    $patchFiles = Read-PatchManifest
    $python = if ($PythonPath) { (Resolve-Path -LiteralPath $PythonPath).Path } else { Find-Python }
    Invoke-Checked $python @((Join-Path $PSScriptRoot 'check_m01_package.py'),$PackageRoot) $PackageRoot 'Complete package and cumulative patch contract'
    Invoke-Checked $python @((Join-Path $PSScriptRoot 'verify_target05612.py'),$TargetRoot,$FullBaselineManifest,'--installed','--validation-inventory') $PackageRoot 'Exact completed M08 target SHA256 verification'
    Verify-PatchCandidateAndBaseline $patchFiles
    Invoke-Checked $python @((Join-Path $PSScriptRoot 'verify_target05612.py'),$PackageRoot,(Join-Path $PackageRoot 'CANDIDATE_SOURCE_SHA256.json')) $PackageRoot 'Complete 056.12A candidate source verification'
    $flutter = Find-Flutter
    $android = Find-AndroidTools
    foreach ($key in @('ANDROID_HOME','ANDROID_SDK_ROOT')) {
        $androidEnvironmentSnapshot[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
        [Environment]::SetEnvironmentVariable($key, [string]$android.Sdk, 'Process')
    }
    if ($ReferenceEvidence) {
        if ($ReferenceAPK -or !$ValidateOnly) { throw 'Historical metadata reference is isolated debug validation only.' }
        $referenceArgs=@('--reference-evidence',$ReferenceEvidence)
        Add-Content -LiteralPath $NativeLogPath -Value 'R53: original APK missing; exact pinned R51 native reference evidence required.' -Encoding Unicode
    } else {
        $reference = Find-ReferenceApk
        $referenceArgs=@('--reference',$reference)
        Write-Host "Reference APK: $reference"
    }
    Write-Host "Selected Java: $($android.Java)"

    # Confirm the old APK is a debuggable Campus Walk installation before building an update.
    $refRaw = & $python $ApkCheck @referenceArgs --build-tools $android.BuildTools --java $android.Java --mode debug 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { throw "Existing APK could not be safely inspected: $refRaw" }
    $refInfo = $refRaw | ConvertFrom-Json
    if ($refInfo.reference.application_id -ne 'com.example.campusos_mobile' -or $refInfo.reference.debuggable -ne $true) {
        throw 'Reference APK is not the expected debuggable Campus Walk application. No files have been changed.'
    }
    $buildNumber = [int]$refInfo.reference.version_code + 1
    if ($buildNumber -gt 2100000000) { throw 'Android version code limit reached.' }
    $apiUrl = 'http://' + (Select-LocalIPv4) + ':8000'

    # Preserve the previously configured Trust client and entitlement public key.
    # Never embed private signing keys or silently build the default-disabled client.
    New-Item -ItemType Directory -Path $testDbDirectory -Force | Out-Null
    $publicDefines = Join-Path $testDbDirectory 'public-dart-defines.json'
    $activeProfile = Join-Path $env:LOCALAPPDATA 'CampusWalk-LiveRuntime\active.json'
    $profileArgs = @((Join-Path $PSScriptRoot 'local_build_profile05611b.py'),'--active',$activeProfile,'--root',$TargetRoot,'--api',$apiUrl,'--output',$publicDefines)
    if ($AutoLanPreviousIP) { $profileArgs += @('--previous-ip',$AutoLanPreviousIP) }
    if (!$DartDefinesFile -and $env:CW_ANDROID_DART_DEFINES_FILE) { $DartDefinesFile = $env:CW_ANDROID_DART_DEFINES_FILE }
    if ($DartDefinesFile) {
        if (!(Test-Path -LiteralPath $DartDefinesFile -PathType Leaf)) { throw 'Specified original Dart defines file missing.' }
        $profileArgs += @('--defines',(Resolve-Path -LiteralPath $DartDefinesFile).Path,'--explicit')
    } else {
        foreach ($dir in @(Get-ChildItem -LiteralPath $env:TEMP -Directory -Filter 'CampusWalk_05607X_Recovery_*' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)) {
            $file = Join-Path $dir.FullName 'dart-defines.json'
            if (Test-Path -LiteralPath $file -PathType Leaf) { $profileArgs += @('--defines',$file) }
        }
    }
    # A profile failure blocks all expensive stages before workers are paused.
    Invoke-Checked $python $profileArgs $PackageRoot 'Existing Trust client configuration preflight'
    if ($ProfileOnly) {
        if ($ProbeDependencies) {
            # Candidate-only copy: never resolve dependencies in the live app or mutate the verified package.
            Invoke-Validation $python @('-I','-B',(Join-Path $PSScriptRoot 'native_preflight_m08.py'),'--database',(Join-Path $Backend 'local_dev.sqlite3'),'--workspace',$PackageRoot,'--temp',$env:TEMP,'--package-bytes',"$((Get-ChildItem -LiteralPath $PackageRoot -File -Recurse | Measure-Object Length -Sum).Sum)") $PackageRoot 'Native database, storage and Python dependency preflight'
            Invoke-Validation $python @('-B',$Preflight,$PackageMobile,'--native') $PackageRoot 'Flutter source asset and Gradle wrapper preflight'
            Invoke-Validation $python @('-B','-m','unittest','discover','-s',(Join-Path $PackageRoot 'scripts'),'-p','test_*.py','-v') $PackageRoot 'Pre-maintenance engineering and Windows guard acceptance'
            $probeMobile = Join-Path $testDbDirectory 'mobile-dependency-probe'
            Copy-Item -LiteralPath $PackageMobile -Destination $probeMobile -Recurse -ErrorAction Stop
            $expectedLockHash = (Get-Content -LiteralPath (Join-Path $PackageRoot 'CANDIDATE_SOURCE_SHA256.json') -Raw | ConvertFrom-Json).'mobile/pubspec.lock'
            if ((Get-Sha256 (Join-Path $probeMobile 'pubspec.lock')) -ne $expectedLockHash) { throw 'Packaged Flutter lock fingerprint mismatch' }
            Invoke-Validation $flutter @('pub','get','--enforce-lockfile') $probeMobile 'Pre-maintenance Flutter lock enforcement'
            if (!$ValidationFailures.Contains('Pre-maintenance Flutter lock enforcement')) {
                if ((Get-Sha256 (Join-Path $probeMobile 'pubspec.lock')) -ne $expectedLockHash) { throw 'Enforced Flutter resolution changed the packaged lock' }
                Invoke-Validation $python @('-B',(Join-Path $PSScriptRoot 'flutter_lock_m08.py'),(Join-Path $probeMobile 'pubspec.lock')) $probeMobile 'Pre-maintenance billing dependency lock contract'
                Invoke-Validation $flutter @('analyze','--no-pub') $probeMobile 'Pre-maintenance Flutter static analysis'
                if (!$ValidationFailures.Contains('Pre-maintenance Flutter lock enforcement') -and !$ValidationFailures.Contains('Pre-maintenance billing dependency lock contract')) {
                    $earlyLock = Join-Path ([Environment]::GetFolderPath('Desktop')) "CampusWalk_05612A_Preflight_Pubspec_$RunId.lock"
                    Copy-Item -LiteralPath (Join-Path $probeMobile 'pubspec.lock') -Destination $earlyLock -ErrorAction Stop
                    if ($PreflightLock) {
                        if (Test-Path -LiteralPath $PreflightLock) { throw 'Preflight lock output already exists' }
                        Copy-Item -LiteralPath $earlyLock -Destination $PreflightLock -ErrorAction Stop
                        if ((Get-Sha256 $PreflightLock) -ne (Get-Sha256 $earlyLock)) { throw 'Preflight lock copy mismatch' }
                    }
                    Write-Host "Enforced packaged lock evidence: $earlyLock"
                }
            }
            if (0 -lt $ValidationFailures.Count) { throw ('Pre-maintenance prerequisites failed: '+($ValidationFailures -join '; ')+". Native report: $NativeLogPath. No workers paused.") }
        }
        Write-Host 'PROFILE ONLY PASSED: no workers paused or live project files changed.' -ForegroundColor Green
        return
    }

    # Installer-specific fixtures run on the actual Windows host, before any worker is paused.
    Invoke-Checked $python @('-B','-m','unittest','discover','-s',(Join-Path $PackageRoot 'scripts'),'-p','test_*.py','-v') $PackageRoot 'Full offline engineering and Windows exclusive-handle acceptance suite'

    # Validation uses a bounded online SQLite snapshot and isolated environments.
    # Never pause live workers for validation. Only the gated unified cutover may acquire maintenance.
    Verify-FullSourceBaseline
    # All validation and APK compilation happen in the extracted package.
    # Django test runner isolates the lock lookup only inside serial in-memory test suites; the live lock is never removed.
    New-Item -ItemType Directory -Path $testDbDirectory -Force | Out-Null
    Save-Environment
    $testEnvironmentSaved = $true
    Set-TestEnvironment $testDbPath

    Invoke-Validation $python @((Join-Path $PSScriptRoot 'rehearse_m08_to_r14.py'),'--source',(Join-Path $Backend 'local_dev.sqlite3'),'--target-root',$TargetRoot,'--workspace',$testDbDirectory,'--output',(Join-Path $LogDirectory 'm08-to-candidate-rehearsal.json')) $PackageRoot 'Disposable M08-to-candidate migration and transactional rollback rehearsal'
    Invoke-Validation $python @('-m','compileall','-q','backend','scripts') $PackageRoot 'Python syntax compilation'
    Invoke-Validation $python @($StaticWorkerTest) $PackageRoot 'Worker guard static contracts'
    Invoke-Validation $python @((Join-Path $PSScriptRoot 'test_apk_upgrade_check056.py')) $PackageRoot 'Reviewed debug APK permission policy regression tests'
    Invoke-Validation $python @((Join-Path $PSScriptRoot 'test_local_build_profile05611b.py')) $PackageRoot 'Local client profile and validation-gate regression tests'
    Invoke-Validation $python @($Preflight,$PackageMobile,'--native') $PackageRoot 'Flutter native asset preflight'

    Push-Location -LiteralPath $PackageBackend
    try {
        $identityProbe="import django,sys; django.setup(); from django.db import connection; from pathlib import Path; assert connection.vendor=='sqlite' and Path(connection.settings_dict['NAME']).resolve()==Path(sys.argv[1]).resolve(); print('ISOLATED_DB_IDENTITY_VERIFIED')"
        Invoke-Checked $python @('-B','-c',$identityProbe,$testDbPath) $PackageBackend 'Isolated Django database identity'
        Invoke-Validation $python @('manage.py','check') $PackageBackend 'Django system checks' 
        Invoke-Validation $python @('manage.py','makemigrations','--check','--dry-run') $PackageBackend 'Migration drift check'
        Invoke-Validation $python @('manage.py','test','--testrunner','config.isolated_test_runner05611b.InstallationTestRunner','--parallel','1','--verbosity','1') $PackageBackend 'Complete Django backend test suite'
        # The main regression suite retains its proven non-Trust profile.
        # Trust URLs and DRF authentication are selected when Django imports settings,
        # not by later TestCase.override_settings. Use the existing synthetic CI
        # Trust-enabled, non-strict profile in a separate fresh process.
        $previousTestTrust = $env:CW_TRUST_ENABLED
        try {
            $env:CW_TRUST_ENABLED = '1'
            $trustRouteProbe = "from django.conf import settings; from django.urls import resolve; from rest_framework.settings import api_settings; from cwic.session_auth052 import SessionAuthentication; assert settings.CWIC_CANDIDATE_ENABLED and settings.CW_TRUST_ENABLED and not settings.CW_TRUST_REQUIRED and not settings.CW_REQUEST_PROOF_REQUIRED and not settings.CW_INTEGRITY_REQUIRED and not settings.CW_OWNER_MFA_REQUIRED and not settings.CW_ANDROID_HARDWARE_REQUIRED; assert SessionAuthentication in api_settings.DEFAULT_AUTHENTICATION_CLASSES; routes = ('challenge/', 'login/', 'refresh/', 'recovery/start/', 'recovery/finish/', 'integrity/challenge/', 'integrity/verify/', 'android-key/challenge/', 'android-key/verify/', 'browser/start/', 'browser/poll/', 'browser/google/callback/', 'trial-appeal/', 'device-retire/'); assert all(resolve('/api/v1/auth/trust/' + route).func for route in routes); print('TRUST_TEST_PROFILE_READY: 14 routes and session authentication verified')"
            Invoke-Validation $python @('manage.py','shell','-c',$trustRouteProbe) $PackageBackend 'Trust integration startup route preflight'
            Invoke-Validation $python @('manage.py','test','--testrunner','config.isolated_test_runner05611b.InstallationTestRunner','--parallel','1','cwic.integration_checks','cwic.integration052','cwic.integration053','cwic.integration054','cwic.integration055d','cwic.integration055e','cwic.integration055f','cwic.integration055g','cwic.integration055h','--verbosity','1') $PackageBackend 'CWIC and trust integration suites'
        }
        finally { $env:CW_TRUST_ENABLED = $previousTestTrust }
    }
    finally { Pop-Location }

    Restore-Environment
    $testEnvironmentSaved = $false

    if ($PreflightLock) {
        if (!$ValidateOnly -or $PreflightLockSHA256 -notmatch '^[a-fA-F0-9]{64}$' -or (Get-Sha256 $PreflightLock) -ne $PreflightLockSHA256) { throw 'Preflight lock fingerprint mismatch' }
        Invoke-Checked $python @('-B',(Join-Path $PSScriptRoot 'flutter_lock_m08.py'),$PreflightLock) $PackageRoot 'Pinned preflight billing lock contract'
        if ((Get-Sha256 (Join-Path $PackageMobile 'pubspec.lock')) -ne $PreflightLockSHA256) { throw 'Packaged lock does not match the pinned preflight lock' }
    }
    $expectedLockHash = (Get-Content -LiteralPath (Join-Path $PackageRoot 'CANDIDATE_SOURCE_SHA256.json') -Raw | ConvertFrom-Json).'mobile/pubspec.lock'
    if ((Get-Sha256 (Join-Path $PackageMobile 'pubspec.lock')) -ne $expectedLockHash) { throw 'Packaged Flutter lock fingerprint mismatch' }
    Invoke-Validation $flutter @('pub','get','--enforce-lockfile') $PackageMobile 'Resolved Flutter lock verification'
    if (!$ValidationFailures.Contains('Resolved Flutter lock verification')) {
        Invoke-Validation $python @('-B',(Join-Path $PSScriptRoot 'flutter_lock_m08.py'),(Join-Path $PackageMobile 'pubspec.lock')) $PackageRoot 'Resolved billing dependency lock contract'
    }
    if ($PreflightLock -and (Get-Sha256 (Join-Path $PackageMobile 'pubspec.lock')) -ne $PreflightLockSHA256) { throw 'Enforced Flutter resolution changed the pinned preflight lock' }
    if ((Get-Sha256 (Join-Path $PackageMobile 'pubspec.lock')) -ne $expectedLockHash) { throw 'Enforced Flutter resolution changed the packaged lock' }
    Invoke-Validation $flutter @('analyze','--no-pub') $PackageMobile 'Flutter static analysis'
    Invoke-Validation $flutter @('test','--no-pub','--reporter','expanded') $PackageMobile 'Complete Flutter test suite'
    # The APK build is independently useful, even if a regression test failed.
    # No APK may leave staging or be integrated if any preceding gate failed.
    if ((Test-Path -LiteralPath $publicDefines -PathType Leaf) -and !$ValidationFailures.Contains('Resolved Flutter lock verification') -and !$ValidationFailures.Contains('Resolved billing dependency lock contract')) {
        Invoke-Validation $flutter @('build','apk','--debug','--no-pub',"--build-number=$buildNumber","--dart-define=CW_APP_BUILD=$buildNumber","--dart-define-from-file=$publicDefines") $PackageMobile 'Android debug APK build'
    } else {
        $ValidationFailures.Add('Android debug APK build (prerequisite failed)')
        Write-Warning 'APK build blocked: verified client configuration or Flutter dependencies unavailable.'
    }
    $built = Join-Path $PackageMobile 'build\app\outputs\flutter-apk\app-debug.apk'
    if (!$ValidationFailures.Contains('Android debug APK build') -and !$ValidationFailures.Contains('Android debug APK build (prerequisite failed)')) {
        Add-Content -LiteralPath $NativeLogPath -Value "`n=== APK signing version and permission compatibility ===" -Encoding Unicode
        $compatibilityExit = 1
        try {
            if (!(Test-Path -LiteralPath $built -PathType Leaf) -or (Get-Item -LiteralPath $built).Length -lt 1048576) { throw 'APK output missing or implausibly small.' }
            $candidateRaw = & $python $ApkCheck @referenceArgs --candidate $built --build-tools $android.BuildTools --java $android.Java --mode debug --reviewed-local-permissions 2>&1 | Out-String
            $apkExit = $LASTEXITCODE
            Add-Content -LiteralPath $NativeLogPath -Value $candidateRaw -Encoding Unicode
            if ($apkExit -ne 0) { throw "APK compatibility verification failed: $candidateRaw" }
            $candidateInfo = $candidateRaw | ConvertFrom-Json
            if ($candidateInfo.compatible_under_checked_rules -ne $true -or $candidateInfo.production_authorized -ne $false) { throw 'APK did not pass the conservative debug-upgrade gate.' }
            $compatibilityExit = 0
        } catch {
            $ValidationFailures.Add('APK signing/version/permission compatibility')
            Write-Warning $_.Exception.Message
            Add-Content -LiteralPath $NativeLogPath -Value ('APK VALIDATION FAILED: ' + $_.Exception.Message) -Encoding Unicode
        } finally {
            Add-Content -LiteralPath $NativeLogPath -Value "EXIT CODE: $compatibilityExit" -Encoding Unicode
        }
    }
    if ((Get-Sha256 (Join-Path $PackageMobile 'pubspec.lock')) -ne $expectedLockHash) { throw 'Flutter validation changed the packaged lock; no APK delivery.' }
    if ($ValidationFailures.Count -gt 0) {
        $summary = 'Candidate validation failed: ' + ($ValidationFailures -join '; ') + '. All independent stages were attempted. No live source changes made.'
        Add-Content -LiteralPath $NativeLogPath -Value $summary -Encoding Unicode
        throw $summary
    }
    New-Item -ItemType Directory -Path $CandidateDir -Force | Out-Null
    Copy-Item -LiteralPath $built -Destination $CandidateAPK -Force
    $CandidateReady = $true
    $apkPass = "PASS: Debug APK built and verified against existing APK. Version code $buildNumber."
    Write-Host $apkPass -ForegroundColor Green
    Add-Content -LiteralPath $NativeLogPath -Value $apkPass -Encoding Unicode

    if ($ValidateOnly) {
        Verify-FullSourceBaseline
        Remove-Item -LiteralPath $CandidateAPK -Force
        $CandidateReady = $false
        Add-Content -LiteralPath $NativeLogPath -Value 'VALIDATE ONLY PASSED: no live source change or APK delivery.' -Encoding Unicode
        Write-Host 'VALIDATE ONLY PASSED: no live source change or APK delivery.' -ForegroundColor Green
        return
    }

    throw 'Legacy live installation permanently disabled; use the separately authorized unified cutover.'

    # Historical unreachable branch retained for provenance.
    # Recheck the exact target baseline immediately before live patch application.
    Verify-FullSourceBaseline
    Verify-PatchCandidateAndBaseline $patchFiles


    Create-Backup $patchFiles
    Apply-Patch $patchFiles

    # Verify the integrated source with an isolated test DB; never migrate or write the live database.
    $testEnvironmentSaved = $true
    Set-TestEnvironment $testDbPath
    Push-Location -LiteralPath $Backend
    try {
        Invoke-Checked $python @('manage.py','check') $Backend 'Installed Django system checks'
        Invoke-Checked $python @('manage.py','makemigrations','--check','--dry-run') $Backend 'Installed migration drift check'
        Invoke-Checked $python @('manage.py','test','--testrunner','config.isolated_test_runner05611b.InstallationTestRunner','--parallel','1','accounts.test_worker_install_guard056y','cwic.integration_checks','--verbosity','1') $Backend 'Installed worker and free-session quota smoke tests'
    }
    finally { Pop-Location }
    Restore-Environment
    $testEnvironmentSaved = $false

    # Verify every patched target file one last time.
    foreach ($item in $patchFiles) {
        $target = Join-Path $TargetRoot ([string]$item.path -replace '/','\')
        if (!(Test-Path -LiteralPath $target -PathType Leaf) -or (Get-Sha256 $target) -ne ([string]$item.candidate_sha256).ToLowerInvariant()) {
            throw "Installed source verification failed: $($item.path)"
        }
    }

    # Deliver the APK and backup before workers resume. No APK is installed automatically.
    $DesktopApk = Join-Path ([Environment]::GetFolderPath('Desktop')) "CampusWalk-05612A-debug-$Stamp.apk"
    Copy-Item -LiteralPath $CandidateAPK -Destination $DesktopApk -Force
    $apkHash = Get-Sha256 $DesktopApk

    $ResumeAttempted = $true
    & $Guard -Action Resume -ProjectRoot $TargetRoot -StatePath $StatePath -Outcome Success
    $Resumed = $true

    Write-Host "`n=== CAMPUS WALK 056.11B SUCCESS ===" -ForegroundColor Green
    Write-Host "APK: $DesktopApk"
    Write-Host "APK SHA256: $apkHash"
    Write-Host "Backup: $BackupZip"
    Write-Host 'Workers: restored to their previous enabled/running states.'
    Write-Host 'Database migrations: none; live database was not modified.'
    Write-Host 'Production authorization: FALSE. Physical-device testing remains required.'
    Write-Host "Installer log: $LogPath"
    Write-Host "Native command report: $NativeLogPath"
}
catch {
    $failure = $_
    Write-Host "Native command report: $NativeLogPath" -ForegroundColor Yellow
    if ($testEnvironmentSaved) { Restore-Environment; $testEnvironmentSaved = $false }
    $rollbackOk = $true
    if ($Paused -and !$Resumed -and $ResumeAttempted) {
        # A resume may have launched a worker before failing. Do not roll back live files until quiescence can be verified.
        Write-Warning "Worker resume failed after verified patch application. Retain backup and guard state; do not start workers manually. State: $StatePath"
    } elseif ($Paused -and !$Resumed) {
        if ($Applied.Count -gt 0) {
            $rollbackOk = Rollback-Patch @($Applied)
        }
        if ($rollbackOk) {
            try {
                & $Guard -Action Resume -ProjectRoot $TargetRoot -StatePath $StatePath -Outcome RollbackVerified
                $Resumed = $true
            }
            catch {
                $rollbackOk = $false
                Write-Warning 'Rollback may be complete, but worker restoration was not verified. The maintenance lock/state were retained where possible. Do not start workers manually.'
            }
        }
        if (!$rollbackOk) {
            Write-Warning "ROLLBACK NOT VERIFIED. Workers must remain paused. State file: $StatePath"
        }
    }
    if ($CandidateReady -and (Test-Path -LiteralPath $CandidateAPK)) { Remove-Item -LiteralPath $CandidateAPK -Force -ErrorAction SilentlyContinue }
    if ($DesktopApk -and (Test-Path -LiteralPath $DesktopApk)) { Remove-Item -LiteralPath $DesktopApk -Force -ErrorAction SilentlyContinue }
    throw $failure
}
finally {
    if ($testEnvironmentSaved) { Restore-Environment }
    if (Test-Path -LiteralPath $testDbDirectory) {
        # Flutter-generated plugin links can point outside this temporary tree. Python
        # 3.8+ rmtree on Windows removes junctions without traversing their targets.
        # Preserve failed cleanup for review; never fall back to recursive PS deletion.
        if ($python) {
            & $python -I -B -c 'import sys,shutil; assert sys.version_info >= (3,8); shutil.rmtree(sys.argv[1])' $testDbDirectory
            if ($LASTEXITCODE -ne 0) { Write-Warning "Temporary validation directory retained: $testDbDirectory" }
        } else { Write-Warning "Temporary validation directory retained: $testDbDirectory" }
    }
    foreach ($key in $androidEnvironmentSnapshot.Keys) { [Environment]::SetEnvironmentVariable($key, $androidEnvironmentSnapshot[$key], 'Process') }
    if ($TranscriptStarted) { try { Stop-Transcript | Out-Null } catch { } }
}
