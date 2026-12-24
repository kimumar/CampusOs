# Dot-source only. Scoped managed-server lifecycle helpers for the future cutover
# coordinator. No commands run when loaded. Never terminate unrelated processes.
Set-StrictMode -Version Latest
function Get-CWManagedServerProfile([string]$TargetRoot) {
    $runtime=Join-Path $env:LOCALAPPDATA 'CampusWalk-LiveRuntime'
    $activePath=Join-Path $runtime 'active.json'
    $activeHash=(Get-FileHash -LiteralPath $activePath -Algorithm SHA256).Hash
    $active=Get-Content -LiteralPath $activePath -Raw|ConvertFrom-Json
    $profile=(Resolve-Path -LiteralPath $active.profile).Path
    $python=(Resolve-Path -LiteralPath $active.python).Path
    $launcher=(Resolve-Path -LiteralPath $active.launcher).Path
    $cfg=Get-Content -LiteralPath $profile -Raw|ConvertFrom-Json
    $root=(Resolve-Path -LiteralPath $TargetRoot).Path
    if((Resolve-Path -LiteralPath $cfg.root).Path -ne $root){throw 'Managed runtime target mismatch.'}
    $ip=[string]$cfg.env.CW_PHONE_FACING_LAN_IP
    $hosts=@(([string]$cfg.env.DJANGO_ALLOWED_HOSTS).Split(',')|ForEach-Object{$_.Trim()})
    if($ip -notmatch '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' -or $hosts -notcontains $ip -or $hosts -contains '*'){throw 'Invalid verified managed LAN profile.'}
    $base=(& $python -I -B -c 'import sys; print(sys._base_executable)'|Out-String).Trim()
    if($LASTEXITCODE -ne 0 -or !$base){throw 'Managed Python identity could not be determined.'}
    [pscustomobject]@{Root=$root;Runtime=$runtime;ActivePath=$activePath;ActiveHash=$activeHash;Profile=$profile;Python=$python;BasePython=$base;Launcher=$launcher;IP=$ip;ProfileHash=(Get-FileHash -LiteralPath $profile -Algorithm SHA256).Hash;LauncherHash=(Get-FileHash -LiteralPath $launcher -Algorithm SHA256).Hash}
}
# R10 records the database path independently of optional DATABASE_URL.
# Use the same read-only profile contract for validation and gated live cutover.
function Get-CWVerifiedLocalDatabase($Profile,[switch]$RequireExplicit) {
    if((Get-FileHash -LiteralPath $Profile.ActivePath -Algorithm SHA256).Hash -ne $Profile.ActiveHash -or (Get-FileHash -LiteralPath $Profile.Profile -Algorithm SHA256).Hash -ne $Profile.ProfileHash -or (Get-FileHash -LiteralPath $Profile.Launcher -Algorithm SHA256).Hash -ne $Profile.LauncherHash){throw 'Managed runtime identity changed before database check.'}
    $helper=Join-Path $PSScriptRoot 'managed_database_profile_m08.py'
    $argsList=@('-I','-B',$helper,'--profile',$Profile.Profile,'--root',$Profile.Root)
    if($RequireExplicit){$argsList+= '--require-explicit'}
    $raw=@(& $Profile.Python @argsList)
    if($LASTEXITCODE -ne 0){throw 'Managed local database profile verification failed. No database changes authorized.'}
    $result=($raw -join "`n")|ConvertFrom-Json
    if($result.declared_database_verified -ne $true){throw 'Managed database profile evidence invalid.'}
    if((Get-FileHash -LiteralPath $Profile.Profile -Algorithm SHA256).Hash -ne $Profile.ProfileHash -or (Get-FileHash -LiteralPath $Profile.ActivePath -Algorithm SHA256).Hash -ne $Profile.ActiveHash -or (Get-FileHash -LiteralPath $Profile.Launcher -Algorithm SHA256).Hash -ne $Profile.LauncherHash){throw 'Managed runtime identity changed during database check.'}
    Write-Host "LOCAL DATABASE PROFILE VERIFIED: $($result.database_url_mode)" -ForegroundColor Green
    return (Join-Path $Profile.Root 'backend\local_dev.sqlite3')
}
function Assert-CWServerMaintenance($Profile,[string]$StatePath) {
    $lock=Join-Path $Profile.Runtime 'maintenance.lock'
    if(!(Test-Path -LiteralPath $lock -PathType Leaf)){throw 'Worker maintenance guard required.'}
    $owner=Get-Content -LiteralPath $lock -Raw|ConvertFrom-Json
    if([string]$owner.state_file -ne [IO.Path]::GetFullPath($StatePath)){throw 'Maintenance owner mismatch.'}
    if((Get-FileHash -LiteralPath $Profile.ActivePath -Algorithm SHA256).Hash -ne $Profile.ActiveHash -or (Get-FileHash -LiteralPath $Profile.Profile -Algorithm SHA256).Hash -ne $Profile.ProfileHash -or (Get-FileHash -LiteralPath $Profile.Launcher -Algorithm SHA256).Hash -ne $Profile.LauncherHash){throw 'Runtime identity changed during maintenance.'}
}
function Test-CWManagedServerHealth([string]$Address) {
    try{$h=Invoke-RestMethod -Uri "http://${Address}:8000/local-health055/" -TimeoutSec 3 -MaximumRedirection 0;return ($h.service -eq 'campus-walk-local' -and $h.status -eq 'ok')}catch{return $false}
}
function Test-CWManagedServerReadiness([string]$Address) {
    try{$h=Invoke-RestMethod -Uri "http://${Address}:8000/local-readiness056/" -TimeoutSec 15 -MaximumRedirection 0;return ($h.service -eq 'campus-walk-local' -and $h.status -eq 'ready' -and $h.full_cwic -eq $true -and $h.trust_enabled -eq $true -and $h.opportunities_enabled -eq $true)}catch{return $false}
}
function Get-CWServerListeners { @(Get-NetTCPConnection -State Listen -ErrorAction Stop|Where-Object{$_.LocalPort -eq 8000}|Select-Object -ExpandProperty OwningProcess -Unique) }
function Test-CWServerCommand($Profile,$Process) {
    if(!$Process){return $false}
    $cmd=[string]$Process.CommandLine
    $lp='(?i)(?:^|\s)"?'+[regex]::Escape($Profile.Launcher)+'"?(?=\s|$)'
    $pp='(?i)(?:^|\s)"?'+[regex]::Escape($Profile.Profile)+'"?(?=\s|$)'
    return ($cmd -match $lp -and $cmd -match $pp -and $cmd -match '(?i)(?:^|\s)"?serve"?(?=\s|$)')
}
function Get-CWVerifiedServerListener($Profile) {
    $ids=@(Get-CWServerListeners)
    if($ids.Count -eq 0){return $null}
    if($ids.Count -ne 1){throw 'Multiple listeners; no managed server operation allowed.'}
    $p=Get-CimInstance Win32_Process -Filter "ProcessId=$($ids[0])" -ErrorAction Stop
    if(!(Test-CWServerCommand $Profile $p)){throw 'Listener is not the exact managed Campus Walk launcher.'}
    if($p.ExecutablePath -eq $Profile.Python){return $p}
    if($p.ExecutablePath -ne $Profile.BasePython){throw 'Unknown listener executable.'}
    $parent=Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ParentProcessId)" -ErrorAction Stop
    if(!$parent -or $parent.ExecutablePath -ne $Profile.Python -or !(Test-CWServerCommand $Profile $parent) -or $parent.CreationDate -gt $p.CreationDate){throw 'Unverified virtual-environment parent.'}
    return $p
}
function Stop-CWManagedServer($Profile,[string]$StatePath,$ExpectedListener=$null) {
    Assert-CWServerMaintenance $Profile $StatePath
    $p=Get-CWVerifiedServerListener $Profile
    if(!$p){return $false}
    if($ExpectedListener -and ($p.ProcessId -ne $ExpectedListener.ProcessId -or $p.CreationDate -ne $ExpectedListener.CreationDate)){throw 'Expected R10 listener identity changed.'}
    if(!(Test-CWManagedServerHealth '127.0.0.1')){throw 'Existing server health not verified.'}
    $again=Get-CWVerifiedServerListener $Profile
    if(!$again -or $again.ProcessId -ne $p.ProcessId -or $again.CreationDate -ne $p.CreationDate){throw 'Listener identity changed.'}
    Assert-CWServerMaintenance $Profile $StatePath
    $process=Get-Process -Id $p.ProcessId -ErrorAction Stop
    if([Math]::Abs(($process.StartTime.ToUniversalTime()-$p.CreationDate.ToUniversalTime()).TotalSeconds) -gt 1){throw 'Process creation mismatch.'}
    Stop-Process -InputObject $process -ErrorAction Stop
    $deadline=(Get-Date).AddSeconds(30)
    while($true){
        $stillRunning=Get-Process -Id $p.ProcessId -ErrorAction SilentlyContinue
        if(!$stillRunning){break}
        if([Math]::Abs(($stillRunning.StartTime.ToUniversalTime()-$p.CreationDate.ToUniversalTime()).TotalSeconds) -gt 1){break}
        if((Get-Date) -ge $deadline){throw 'Managed server process did not exit; retain maintenance guard and do not open the database.'}
        Start-Sleep -Milliseconds 250
    }
    while(@(Get-CWServerListeners).Count){if((Get-Date) -ge $deadline){throw 'Listener did not become idle.'};Start-Sleep -Milliseconds 500}
    return $true
}
function Confirm-CWCandidateDatabase($Profile) {
    $before=Get-CWVerifiedServerListener $Profile
    if(!$before){throw 'No verified listener for effective database check.'}
    $h=Invoke-RestMethod -Uri 'http://127.0.0.1:8000/local-readiness056/' -TimeoutSec 15 -MaximumRedirection 0
    $after=Get-CWVerifiedServerListener $Profile
    if(!$after -or $after.ProcessId -ne $before.ProcessId -or $after.CreationDate -ne $before.CreationDate -or $h.runtime_database_matches -ne $true -or $h.listener_pid -ne $before.ProcessId -or $h.status -ne 'ready'){throw 'Effective candidate database or listener identity not verified.'}
}
function Start-CWManagedServer($Profile,[string]$StatePath,[string]$LogDirectory,[switch]$LoopbackOnly) {
    Assert-CWServerMaintenance $Profile $StatePath
    if(@(Get-CWServerListeners).Count){throw 'Port occupied; no duplicate server started.'}
    $wrapper=Join-Path $PSScriptRoot 'bounded_server_output_r123.py'
    if(!(Test-Path -LiteralPath $wrapper -PathType Leaf)){throw 'Bounded server diagnostics wrapper missing.'}
    $diag=Join-Path $Profile.Runtime 'server-diagnostics-r123'
    $token=[guid]::NewGuid().ToString('N')
    $drainDeadline=(Get-Date).AddSeconds(30)
    while(Test-Path -LiteralPath (Join-Path $diag 'active.lock')){if((Get-Date) -ge $drainDeadline){throw 'Previous diagnostic writer still active or requires assisted recovery.'};Start-Sleep -Milliseconds 250}
    if(@(Get-ChildItem -LiteralPath $diag -Filter 'server-*.log' -File -ErrorAction SilentlyContinue).Count -gt 14){throw 'Diagnostic inventory full; archive evidence before restarting.'}
    @{directory=$diag;token=$token} | ConvertTo-Json -Compress | Set-Content -LiteralPath (Join-Path $LogDirectory ('server-'+$token+'.pointer.json')) -Encoding UTF8
    $argsText='-I -B "{0}" "{1}" "{2}" {3} {4} "{5}" {6}' -f $wrapper,$Profile.Launcher,$Profile.Profile,$Profile.LauncherHash,$Profile.ProfileHash,$diag,$token
    $proc=Start-Process -FilePath $Profile.Python -ArgumentList $argsText -WorkingDirectory (Join-Path $Profile.Root 'backend') -WindowStyle Hidden -PassThru
    $deadline=(Get-Date).AddSeconds(120)
    while((Get-Date) -lt $deadline){
        if($proc.HasExited){throw 'Managed launcher exited; retain guard and logs.'}
        if((Test-CWManagedServerHealth '127.0.0.1') -and (Test-CWManagedServerReadiness '127.0.0.1') -and ($LoopbackOnly -or ((Test-CWManagedServerHealth $Profile.IP) -and (Test-CWManagedServerReadiness $Profile.IP)))){
            $verified=Get-CWVerifiedServerListener $Profile
            if(!$verified){throw 'Restarted listener not verified.'}
            return $verified
        }
        Start-Sleep -Seconds 2
    }
    throw 'Managed server restart not verified; retain maintenance state.'
}
