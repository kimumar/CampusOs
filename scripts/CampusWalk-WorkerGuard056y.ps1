[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidateSet('Pause','Resume','AssertPaused','Probe')][string]$Action,
    [Parameter(Mandatory=$true)][string]$ProjectRoot,
    [Parameter(Mandatory=$true)][string]$StatePath,
    [ValidateRange(15,900)][int]$TimeoutSeconds = 300,
    [ValidateSet('Success','RollbackVerified')][string]$Outcome,
    [string]$ResumeEvidencePath='' 
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$ProjectRoot = (Resolve-Path -LiteralPath $ProjectRoot).Path
$Backend = Join-Path $ProjectRoot 'backend'
if (!(Test-Path -LiteralPath (Join-Path $Backend 'manage.py') -PathType Leaf)) {
    throw 'Campus Walk backend identity could not be verified.'
}

$RuntimeRoot = Join-Path $env:LOCALAPPDATA 'CampusWalk-LiveRuntime'
$MaintenanceLock = Join-Path $RuntimeRoot 'maintenance.lock'
$StatePath = [IO.Path]::GetFullPath($StatePath)
$Specs = @(
    [pscustomobject]@{ Key='daily'; Name='CampusWalk-CampusGigs-Daily'; Script=(Join-Path $ProjectRoot 'scripts\Run-CampusGigs-Daily.ps1') },
    [pscustomobject]@{ Key='weekly'; Name='CampusWalk-CampusGigs-Weekly'; Script=(Join-Path $ProjectRoot 'scripts\Run-CampusGigs-Weekly.ps1') },
    [pscustomobject]@{ Key='autopilot'; Name='CampusWalk-CWIC-Autopilot'; Script=(Join-Path $ProjectRoot 'scripts\Run-CampusWalk-Autopilot.ps1') }
)

function Get-VerifiedTaskSnapshot {
    $rows = @()
    foreach ($spec in $Specs) {
        $found = @(Get-ScheduledTask -TaskName $spec.Name -ErrorAction SilentlyContinue)
        if ($found.Count -gt 1) { throw "Ambiguous Campus Walk task identity: $($spec.Name)" }
        if ($found.Count -eq 0) {
            $rows += [pscustomobject]@{
                Key=$spec.Key; Name=$spec.Name; Script=$spec.Script; Present=$false
                TaskPath=''; WasEnabled=$false; WasRunning=$false
            }
            continue
        }
        $task = $found[0]
        $actions = @($task.Actions)
        if ($actions.Count -ne 1) { throw "Refusing unverified task action: $($spec.Name)" }
        $action = $actions[0]
        if ([IO.Path]::GetFileName([string]$action.Execute) -ine 'powershell.exe') {
            throw "Refusing unexpected executable for $($spec.Name)"
        }
        $escaped = [regex]::Escape($spec.Script)
        $pattern = '(?i)^\s*(?:(?:-NoProfile|-NonInteractive|-NoLogo|-ExecutionPolicy\s+Bypass)\s+)*-File\s+(?:"' + $escaped + '"|' + $escaped + ')\s*$'
        if ([string]$action.Arguments -notmatch $pattern) {
            throw "Refusing unexpected script path for $($spec.Name)"
        }
        if (!(Test-Path -LiteralPath $spec.Script -PathType Leaf)) {
            throw "Expected worker runner is missing: $($spec.Script)"
        }
        $rows += [pscustomobject]@{
            Key=$spec.Key; Name=$spec.Name; Script=$spec.Script; Present=$true
            TaskPath=[string]$task.TaskPath; WasEnabled=[bool]$task.Settings.Enabled
            WasRunning=([string]$task.State -eq 'Running'); MultipleInstances=[string]$task.Settings.MultipleInstances
        }
    }
    return $rows
}

function Get-CurrentTaskState([object]$Row) {
    $task = Get-ScheduledTask -TaskName $Row.Name -TaskPath $Row.TaskPath -ErrorAction Stop
    return [string]$task.State
}

function Get-RunnerProcesses([object]$Row, [object[]]$ProcessSnapshot=$null) {
    $escaped = [regex]::Escape($Row.Script)
    $pattern = '(?i)(?:^|\s)-File\s+"?' + $escaped + '"?(?=\s|$)'
    if ($null -eq $ProcessSnapshot) { $ProcessSnapshot = @(Get-CimInstance Win32_Process -ErrorAction Stop) }
    return @($ProcessSnapshot | Where-Object {
        $_.Name -in @('powershell.exe','pwsh.exe') -and [string]$_.CommandLine -match $pattern
    })
}

function Get-RuntimeWorkerProcesses([object[]]$ProcessSnapshot=$null) {
    if (!(Test-Path -LiteralPath (Join-Path $RuntimeRoot 'active.json') -PathType Leaf)) { return @() }
    $runtime = Get-Content -LiteralPath (Join-Path $RuntimeRoot 'active.json') -Raw | ConvertFrom-Json
    foreach ($field in @('python','launcher','profile')) {
        if ($runtime.$field -isnot [string] -or [string]::IsNullOrWhiteSpace($runtime.$field)) {
            throw 'Active runtime profile is incomplete; refusing to assume workers are stopped.'
        }
    }
    $pythonName = [IO.Path]::GetFileName([string]$runtime.python)
    $launcherPattern = [regex]::Escape([string]$runtime.launcher)
    $profilePattern = [regex]::Escape([string]$runtime.profile)
    $kindPattern = '(?i)(?:^|\s)["'']?(?:daily|weekly|autopilot)["'']?(?:\s|$)'
    if ($null -eq $ProcessSnapshot) { $ProcessSnapshot = @(Get-CimInstance Win32_Process -ErrorAction Stop) }
    return @($ProcessSnapshot | Where-Object {
        $_.Name -ieq $pythonName -and [string]$_.CommandLine -match $launcherPattern -and
        [string]$_.CommandLine -match $profilePattern -and [string]$_.CommandLine -match $kindPattern
    })
}

function Get-RuntimeSnapshot([object[]]$ProcessSnapshot=$null) {
    $activePath = Join-Path $RuntimeRoot 'active.json'
    if (!(Test-Path -LiteralPath $activePath -PathType Leaf)) {
        return [pscustomobject]@{ Present=$false; Python=''; Launcher=''; Profile=''; RunningKinds=@() }
    }
    $runtime = Get-Content -LiteralPath $activePath -Raw | ConvertFrom-Json
    foreach ($field in @('python','launcher','profile')) {
        if ($runtime.$field -isnot [string] -or [string]::IsNullOrWhiteSpace($runtime.$field)) {
            throw 'Active runtime profile is incomplete; refusing to proceed.'
        }
    }
    $processes = @(Get-RuntimeWorkerProcesses -ProcessSnapshot $ProcessSnapshot)
    $kinds = @()
    foreach ($process in $processes) {
        foreach ($kind in @('daily','weekly','autopilot')) {
            $pattern = '(?i)(?:^|\s)["'']?' + $kind + '["'']?(?:\s|$)'
            if ([string]$process.CommandLine -match $pattern) { $kinds += $kind; break }
        }
    }
    return [pscustomobject]@{
        Present=$true; Python=[string]$runtime.python; Launcher=[string]$runtime.launcher
        Profile=[string]$runtime.profile; RunningKinds=@($kinds | Sort-Object -Unique)
    }
}

function Write-MaintenanceLock([string]$Reason, [switch]$CreateNew) {
    New-Item -ItemType Directory -Path $RuntimeRoot -Force | Out-Null
    $payload = [ordered]@{
        product='Campus Walk'; reason=$Reason; created_at=(Get-Date).ToUniversalTime().ToString('o')
        process_id=$PID; state_file=$StatePath
    } | ConvertTo-Json -Depth 4
    if ($CreateNew) {
        $bytes = [Text.UTF8Encoding]::new($false).GetBytes($payload)
        $stream = [IO.File]::Open($MaintenanceLock, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::Read)
        try { $stream.Write($bytes,0,$bytes.Length); $stream.Flush($true) }
        finally { $stream.Dispose() }
    } else {
        if (Test-Path -LiteralPath $MaintenanceLock) {
            $owner = Get-Content -LiteralPath $MaintenanceLock -Raw | ConvertFrom-Json
            if ([string]$owner.state_file -ne $StatePath) { throw 'Maintenance lock is owned by another installation.' }
        }
        [IO.File]::WriteAllText($MaintenanceLock, $payload, [Text.UTF8Encoding]::new($false))
    }
}

function Restore-Workers([string]$RestoreOutcome) {
    if (!(Test-Path -LiteralPath $StatePath -PathType Leaf)) { throw 'Worker restoration state is missing.' }
    $state = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
    if ($state.project_root -ne $ProjectRoot) { throw 'Worker state belongs to a different Campus Walk project.' }
    if ($RestoreOutcome -notin @('Success','RollbackVerified')) { throw 'Workers may resume only after success or verified rollback.' }
    if($ResumeEvidencePath -and (Test-Path -LiteralPath $ResumeEvidencePath)){throw 'Existing resume evidence must be reconciled, not replayed.'}

    # Revalidate every task that existed before the pause. Never touch a replacement task.
    $current = Get-VerifiedTaskSnapshot
    foreach ($prior in @($state.tasks)) {
        $now = @($current | Where-Object { $_.Key -eq $prior.Key }) | Select-Object -First 1
        if (!$now -or $now.Present -ne $prior.Present -or $now.Name -ne $prior.Name -or $now.TaskPath -ne $prior.TaskPath -or $now.Script -ne $prior.Script) {
            throw "Worker task identity changed during installation: $($prior.Name). Workers remain paused."
        }
    }
    if ($state.runtime.Present) {
        $activePath = Join-Path $RuntimeRoot 'active.json'
        if (!(Test-Path -LiteralPath $activePath -PathType Leaf)) { throw 'Previously active live runtime disappeared; workers remain paused.' }
        $runtimeNow = Get-Content -LiteralPath $activePath -Raw | ConvertFrom-Json
        if ([string]$runtimeNow.python -ne [string]$state.runtime.Python -or [string]$runtimeNow.launcher -ne [string]$state.runtime.Launcher -or [string]$runtimeNow.profile -ne [string]$state.runtime.Profile) {
            throw 'Live runtime identity changed during installation; workers remain paused.'
        }
    }

    # Keep the launch gate in place while restoring the original schedule states.
    if (!(Test-Path -LiteralPath $MaintenanceLock)) { Write-MaintenanceLock 'resume' -CreateNew }
    $owner = Get-Content -LiteralPath $MaintenanceLock -Raw | ConvertFrom-Json
    if ([string]$owner.state_file -ne $StatePath) { throw 'Maintenance lock is owned by another installation.' }
    $lastRuns = @{}
    $resumeCheckpoint = "$StatePath.resume-intent.json"
    $resuming = Test-Path -LiteralPath $resumeCheckpoint -PathType Leaf
    $stateHash=(Get-FileHash -LiteralPath $StatePath -Algorithm SHA256).Hash.ToLowerInvariant()
    if($resuming){
        $checkpoint=Get-Content -LiteralPath $resumeCheckpoint -Raw|ConvertFrom-Json
        if($checkpoint.schema -ne 1 -or $checkpoint.state_sha256 -ne $stateHash -or $checkpoint.outcome -ne $RestoreOutcome){throw 'Worker resume checkpoint identity mismatch.'}
    }
    $savedTimes=[ordered]@{}
    foreach ($prior in @($state.tasks)) {
        if ($prior.Present -and $prior.WasEnabled -and $prior.WasRunning) {
            if($resuming){
                $entry=$checkpoint.last_runs.PSObject.Properties[$prior.Key]
                if(!$entry){throw 'Worker resume timestamp missing.'}
                $lastRuns[$prior.Key]=[datetime]::Parse([string]$entry.Value,$null,[Globalization.DateTimeStyles]::RoundtripKind)
            }else{
                $lastRuns[$prior.Key] = (Get-ScheduledTaskInfo -TaskName $prior.Name -TaskPath $prior.TaskPath -ErrorAction Stop).LastRunTime
                $savedTimes[$prior.Key]=$lastRuns[$prior.Key].ToString('o')
            }
        }
    }
    if(!$resuming){
        $checkpointBytes=[Text.UTF8Encoding]::new($false).GetBytes(([ordered]@{schema=1;state_sha256=$stateHash;outcome=$RestoreOutcome;last_runs=$savedTimes}|ConvertTo-Json -Depth 5))
        $checkpointStream=[IO.File]::Open($resumeCheckpoint,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::Read)
        try{$checkpointStream.Write($checkpointBytes,0,$checkpointBytes.Length);$checkpointStream.Flush($true)}finally{$checkpointStream.Dispose()}
    }
    function Write-CWResumeLaunchIntent([string]$Name){
        $intent="$StatePath.resume-$Name.intent"
        if(Test-Path -LiteralPath $intent){throw "Earlier $Name launch intent is ambiguous; do not launch twice."}
        $f=[IO.File]::Open($intent,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::Read)
        try{$b=[Text.UTF8Encoding]::new($false).GetBytes($stateHash);$f.Write($b,0,$b.Length);$f.Flush($true)}finally{$f.Dispose()}
    }
    try {
        foreach ($prior in @($state.tasks)) {
            if (!$prior.Present -or !$prior.WasEnabled) { continue }
            $task = Get-ScheduledTask -TaskName $prior.Name -TaskPath $prior.TaskPath -ErrorAction Stop
            if (!$task.Settings.Enabled) { Enable-ScheduledTask -TaskName $prior.Name -TaskPath $prior.TaskPath | Out-Null }
        }

        # Release the launch gate only after every previously enabled schedule is restored.
        if (Test-Path -LiteralPath $MaintenanceLock) { Remove-Item -LiteralPath $MaintenanceLock -Force }

        # Restart only workers that were actually running and enabled before the pause.
        foreach ($prior in @($state.tasks)) {
            if (!$prior.Present -or !$prior.WasEnabled -or !$prior.WasRunning) { continue }
            $currentState = Get-CurrentTaskState $prior
            if ($currentState -notin @('Running','Queued')) {
                if ($currentState -ne 'Ready') { throw "Cannot safely restart $($prior.Name) from state $currentState" }
                $info=Get-ScheduledTaskInfo -TaskName $prior.Name -TaskPath $prior.TaskPath -ErrorAction Stop
                if($info.LastRunTime -gt $lastRuns[$prior.Key]){
                    if($info.LastTaskResult -ne 0){throw "Previously attempted worker $($prior.Name) failed; review rather than relaunching."}
                    continue
                }
                Write-CWResumeLaunchIntent ('task-'+$prior.Key)
                Start-ScheduledTask -TaskName $prior.Name -TaskPath $prior.TaskPath
            }
        }

        # Restore manually launched live-runtime workers only when they were running before
        # and no previously-running scheduled task already owns that worker kind.
        if ($state.runtime.Present) {
            foreach ($kind in @($state.runtime.RunningKinds)) {
                $scheduled = @($state.tasks | Where-Object { $_.Key -eq $kind -and $_.Present -and $_.WasEnabled -and $_.WasRunning }).Count -gt 0
                if ($scheduled) { continue }
                $runningNow = @(Get-RuntimeWorkerProcesses | Where-Object { [string]$_.CommandLine -match ('(?i)(?:^|\s)["'']?' + [regex]::Escape([string]$kind) + '["'']?(?:\s|$)') })
                if ($runningNow.Count -eq 0) {
                    Write-CWResumeLaunchIntent ('runtime-'+$kind)
                    $runtime = Get-Content -LiteralPath (Join-Path $RuntimeRoot 'active.json') -Raw | ConvertFrom-Json
                    $runtimeArguments = @('-I','-B',('"' + [string]$runtime.launcher + '"'),('"' + [string]$kind + '"'),('"' + [string]$runtime.profile + '"'))
                    $runtimeProcess = Start-Process -FilePath ([string]$runtime.python) -ArgumentList $runtimeArguments -WorkingDirectory (Split-Path -Parent ([string]$runtime.launcher)) -WindowStyle Hidden -PassThru
                    if ($runtimeProcess.WaitForExit(2000) -and $runtimeProcess.ExitCode -ne 0) { throw "Previously running $kind runtime worker exited with code $($runtimeProcess.ExitCode)" }
                }
            }
        }

        foreach ($prior in @($state.tasks)) {
            if (!$prior.Present) { continue }
            $currentState = Get-CurrentTaskState $prior
            if ($prior.WasEnabled -and $currentState -eq 'Disabled') { throw "Schedule was not restored: $($prior.Name)" }
            if ($prior.WasRunning -and $prior.WasEnabled) {
                # Scheduler launch is asynchronous. Accept an observed running task or a new successful completed run, never an old result.
                $resumeDeadline = (Get-Date).AddSeconds(45)
                do {
                    $currentState = Get-CurrentTaskState $prior
                    $info = Get-ScheduledTaskInfo -TaskName $prior.Name -TaskPath $prior.TaskPath -ErrorAction Stop
                    $startedAfterPause = $info.LastRunTime -gt $lastRuns[$prior.Key]
                    if ($currentState -eq 'Running') { break }
                    if ($startedAfterPause -and $currentState -eq 'Ready' -and $info.LastTaskResult -eq 0) { break }
                    if ((Get-Date) -ge $resumeDeadline) { throw "Previously running worker restart not verified: $($prior.Name) (state $currentState; code $($info.LastTaskResult))" }
                    Start-Sleep -Seconds 1
                } while ($true)
            }
            if (!$prior.WasEnabled -and $currentState -ne 'Disabled') { Disable-ScheduledTask -TaskName $prior.Name -TaskPath $prior.TaskPath | Out-Null }
        }
    }
    catch {
        Write-MaintenanceLock 'resume-failed'
        foreach ($prior in @($state.tasks)) {
            if (!$prior.Present -or !$prior.WasEnabled) { continue }
            try { Disable-ScheduledTask -TaskName $prior.Name -TaskPath $prior.TaskPath | Out-Null } catch { }
        }
        throw
    }

    if ($ResumeEvidencePath) {
        if (Test-Path -LiteralPath $ResumeEvidencePath) { throw 'Resume evidence already exists' }
        if (Test-Path -LiteralPath $MaintenanceLock) { throw 'Maintenance gate still present' }
        $verifiedTasks = @(Get-VerifiedTaskSnapshot)
        foreach ($prior in @($state.tasks)) {
            $now = @($verifiedTasks | Where-Object { $_.Key -eq $prior.Key })
            if ($now.Count -ne 1 -or $now[0].Present -ne $prior.Present -or $now[0].WasEnabled -ne $prior.WasEnabled) { throw 'Schedule restoration not verified' }
        }
        $evidence = [ordered]@{product='Campus Walk';project_root=$ProjectRoot;outcome=$RestoreOutcome;worker_state_sha256=(Get-FileHash -LiteralPath $StatePath -Algorithm SHA256).Hash.ToLowerInvariant();tasks=$verifiedTasks;verified_at=(Get-Date).ToUniversalTime().ToString('o')}
        $bytes=[Text.UTF8Encoding]::new($false).GetBytes(($evidence|ConvertTo-Json -Depth 8))
        $stream=[IO.File]::Open($ResumeEvidencePath,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::Read)
        try {$stream.Write($bytes,0,$bytes.Length);$stream.Flush($true)} finally {$stream.Dispose()}
    } elseif (Test-Path -LiteralPath $StatePath) { Remove-Item -LiteralPath $StatePath -Force }
    Write-Output "WORKER_GUARD_RESUMED:$RestoreOutcome"
}

# Read-only scheduler/runtime identity probe before maintenance. Pause rechecks all identities.
if ($Action -eq 'Probe') {
    if (Test-Path -LiteralPath $MaintenanceLock) { throw 'Existing Campus Walk maintenance session requires recovery.' }
    $probeRows = @(Get-VerifiedTaskSnapshot)
    $probeRuntime = Get-RuntimeSnapshot
    foreach ($row in $probeRows) { $null = @(Get-RunnerProcesses $row) }
    Write-Output 'WORKER_GUARD_PREFLIGHT_OK'
    return
}

if ($Action -eq 'AssertPaused') {
    if (!(Test-Path -LiteralPath $StatePath -PathType Leaf) -or !(Test-Path -LiteralPath $MaintenanceLock -PathType Leaf)) { throw 'Missing maintenance evidence' }
    $saved = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
    $owner = Get-Content -LiteralPath $MaintenanceLock -Raw | ConvertFrom-Json
    if ($saved.version -ne 1 -or $saved.product -ne 'Campus Walk' -or $saved.project_root -ne $ProjectRoot -or $owner.product -ne 'Campus Walk' -or $owner.state_file -ne $StatePath -or $owner.reason -ne 'installation') { throw 'Maintenance identity mismatch' }
    $current = @(Get-VerifiedTaskSnapshot)
    if (@($saved.tasks).Count -ne $Specs.Count -or $current.Count -ne $Specs.Count) { throw 'Incomplete worker snapshot' }
    $guardProcesses = @(Get-CimInstance Win32_Process -ErrorAction Stop)
    foreach ($row in $current) {
        $prior = @($saved.tasks | Where-Object { $_.Key -eq $row.Key })
        if ($prior.Count -ne 1 -or $prior[0].Present -ne $row.Present -or $prior[0].Name -ne $row.Name -or $prior[0].Script -ne $row.Script -or $prior[0].TaskPath -ne $row.TaskPath) { throw 'Task inventory changed' }
        if ($row.Present -and ($row.WasEnabled -or $row.MultipleInstances -ne 'IgnoreNew' -or (Get-CurrentTaskState $row) -ne 'Disabled')) { throw 'Worker schedule not fenced' }
        if (@(Get-RunnerProcesses $row -ProcessSnapshot $guardProcesses).Count -gt 0) { throw 'Worker runner still active' }
    }
    $runtimeNow = Get-RuntimeSnapshot -ProcessSnapshot $guardProcesses
    if ($runtimeNow.Present -ne $saved.runtime.Present -or $runtimeNow.Python -ne $saved.runtime.Python -or $runtimeNow.Launcher -ne $saved.runtime.Launcher -or $runtimeNow.Profile -ne $saved.runtime.Profile -or @(Get-RuntimeWorkerProcesses -ProcessSnapshot $guardProcesses).Count -gt 0) { throw 'Runtime worker identity or activity changed' }
    Write-Output 'WORKER_GUARD_QUIESCENT'
    return
}

if ($Action -eq 'Resume') {
    if (!$Outcome) { throw 'Resume requires -Outcome Success or RollbackVerified.' }
    Restore-Workers $Outcome
    return
}

if (Test-Path -LiteralPath $StatePath) { throw 'A worker pause state already exists; refusing to overwrite it.' }
if (Test-Path -LiteralPath $MaintenanceLock) { throw 'An existing Campus Walk maintenance lock requires verified recovery; refusing to overwrite it.' }
$stateDirectory = Split-Path -Parent $StatePath
New-Item -ItemType Directory -Path $stateDirectory -Force | Out-Null

# Validate all known task identities before changing any schedule.
$rows = Get-VerifiedTaskSnapshot
$runtimeSnapshot = Get-RuntimeSnapshot
$state = [ordered]@{
    version=1; product='Campus Walk'; project_root=$ProjectRoot
    created_at=(Get-Date).ToUniversalTime().ToString('o'); tasks=@($rows); runtime=$runtimeSnapshot
}
[IO.File]::WriteAllText($StatePath, ($state | ConvertTo-Json -Depth 8), [Text.UTF8Encoding]::new($false))

# Acquire the gate atomically before changing any schedule; a competing installer must not restore or delete another installer's gate.
try { Write-MaintenanceLock 'installation' -CreateNew }
catch {
    # Preserve the snapshot if lock creation partially succeeded; never delete an unknown lock.
    if (!(Test-Path -LiteralPath $MaintenanceLock)) { Remove-Item -LiteralPath $StatePath -Force -ErrorAction SilentlyContinue }
    throw
}
try {
    # The file gate closes the launch race before Task Scheduler is disabled.
    foreach ($row in $rows) {
        if ($row.Present -and $row.WasEnabled) {
            Disable-ScheduledTask -TaskName $row.Name -TaskPath $row.TaskPath | Out-Null
        }
    }

    # Enforce the owner-console single-instance contract without changing triggers or actions.
    foreach ($row in $rows) {
        if (!$row.Present) { continue }
        $task = Get-ScheduledTask -TaskName $row.Name -TaskPath $row.TaskPath -ErrorAction Stop
        if ([string]$task.Settings.MultipleInstances -ne 'IgnoreNew') {
            $settings = $task.Settings
            $settings.MultipleInstances = 'IgnoreNew'
            Set-ScheduledTask -TaskName $row.Name -TaskPath $row.TaskPath -Settings $settings | Out-Null
            $verified = Get-ScheduledTask -TaskName $row.Name -TaskPath $row.TaskPath -ErrorAction Stop
            if ([string]$verified.Settings.MultipleInstances -ne 'IgnoreNew') { throw "Could not enforce single-instance execution for $($row.Name)" }
        }
    }

    # Use cooperative DB stop requests only when the runtime identity is proven local SQLite.
    $activeRuntime = Join-Path $RuntimeRoot 'active.json'
    $databaseUrl = [string]$env:DATABASE_URL
    $remoteOrUnknown = (Test-Path -LiteralPath $activeRuntime) -or
        ($databaseUrl -and $databaseUrl -notmatch '(?i)^sqlite:') -or
        [bool]$env:CW_DB_HOST -or $env:CAMPUS_WALK_PRODUCTION_SECURITY -eq '1' -or
        ($env:DJANGO_SETTINGS_MODULE -and $env:DJANGO_SETTINGS_MODULE -ne 'config.settings')

    if (!$remoteOrUnknown) {
        $pythonCandidates = @(
            (Join-Path $ProjectRoot '.venv\Scripts\python.exe'),
            (Join-Path $Backend '.venv\Scripts\python.exe')
        )
        if ($env:LOCALAPPDATA) {
            $recoveries = Get-ChildItem -LiteralPath $env:LOCALAPPDATA -Directory -Filter 'CampusWalk-Recovery-*' -ErrorAction SilentlyContinue | Sort-Object LastWriteTimeUtc -Descending
            foreach ($recovery in $recoveries) { $pythonCandidates += Join-Path $recovery.FullName 'venv\Scripts\python.exe' }
        }
        $python = $pythonCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
        $helper = Join-Path $PSScriptRoot 'worker_pause_request056y.py'
        if ($python -and (Test-Path -LiteralPath $helper -PathType Leaf)) {
            & $python $helper --backend $Backend --timeout $TimeoutSeconds
            $helperCode = $LASTEXITCODE
            if ($helperCode -notin @(0,3)) { throw "Cooperative worker stop did not complete (exit $helperCode)." }
        }
    }

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ($true) {
        $stillRunning = @()
        foreach ($row in $rows) {
            if (!$row.Present) { continue }
            $currentState = Get-CurrentTaskState $row
            $processes = @(Get-RunnerProcesses $row)
            if ($currentState -in @('Running','Queued') -or $processes.Count -gt 0) { $stillRunning += $row.Name }
        }
        $runtimeProcesses = @(Get-RuntimeWorkerProcesses)
        if ($runtimeProcesses.Count -gt 0) { $stillRunning += 'CampusWalk-LiveRuntime' }
        if ($stillRunning.Count -eq 0) { break }
        if ((Get-Date) -ge $deadline) {
            throw ('Timed out waiting for safe worker completion: ' + ($stillRunning -join ', '))
        }
        Start-Sleep -Seconds 2
    }

    Write-Output 'WORKER_GUARD_PAUSED'
    Write-Output $StatePath
}
catch {
    $pauseError = $_
    try {
        Restore-Workers 'RollbackVerified'
    }
    catch {
        Write-Error 'Worker pause failed and automatic restoration could not be verified. Maintenance lock and state file were retained; do not start workers manually.'
    }
    throw $pauseError
}
