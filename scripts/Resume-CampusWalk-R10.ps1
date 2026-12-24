[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$Desktop=[Environment]::GetFolderPath('Desktop')
$Root=(Resolve-Path -LiteralPath (Join-Path $Desktop 'CampusOS')).Path
$Runtime=Join-Path $env:LOCALAPPDATA 'CampusWalk-LiveRuntime'
$ActivePath=Join-Path $Runtime 'active.json'
$Lock=Join-Path $Runtime 'maintenance.lock'
if(Test-Path -LiteralPath $Lock){throw 'Existing maintenance lock. Do not run concurrently.'}
$Active=Get-Content -LiteralPath $ActivePath -Raw|ConvertFrom-Json
$Profile=(Resolve-Path -LiteralPath $Active.profile).Path
$Python=(Resolve-Path -LiteralPath $Active.python).Path
$Launcher=(Resolve-Path -LiteralPath $Active.launcher).Path
$Config=Get-Content -LiteralPath $Profile -Raw|ConvertFrom-Json
if((Resolve-Path -LiteralPath $Config.root).Path -ne $Root){throw 'Runtime project mismatch.'}
$LocalIP=[string]$Config.env.CW_PHONE_FACING_LAN_IP
$Allowed=@(([string]$Config.env.DJANGO_ALLOWED_HOSTS).Split(',')|ForEach-Object{$_.Trim()})
if($LocalIP -notmatch '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' -or $Allowed -notcontains $LocalIP -or $Allowed -contains '*'){throw 'Managed LAN profile invalid. No changes made.'}
$ipRows=@(Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred|Where-Object{!$_.SkipAsSource -and $_.IPAddress -eq $LocalIP})
if($ipRows.Count -ne 1){throw 'LAN address changed again. No changes made.'}
$Package=Split-Path -Parent $PSScriptRoot
$Installer=Join-Path $PSScriptRoot 'Install-CampusWalk-05611B.ps1'
$Work=Join-Path $Runtime ('r10-reload-'+[guid]::NewGuid().ToString('N'))
$Candidates=@(Get-ChildItem -LiteralPath $Runtime -Directory -Filter 'network-repair-*'|Sort-Object LastWriteTimeUtc -Descending|ForEach-Object{Join-Path $_.FullName 'public-defines.json'}|Where-Object{Test-Path -LiteralPath $_ -PathType Leaf})
if($Candidates.Count -eq 0){throw 'Verified AutoLAN public definitions missing. No changes made.'}
$Defines=$Candidates[0]
$ArgsList=@('-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',$Installer,'-TargetRoot',$Root,'-LocalIP',$LocalIP,'-DartDefinesFile',$Defines,'-WorkerTimeoutSeconds','900')
function Listeners { @(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue|Select-Object -ExpandProperty OwningProcess -Unique) }
function Test-Command($p){
    if(!$p){return $false}
    $cmd=[string]$p.CommandLine
    $lp='(?i)(?:^|\s)"?'+[regex]::Escape($Launcher)+'"?(?=\s|$)'
    $pp='(?i)(?:^|\s)"?'+[regex]::Escape($Profile)+'"?(?=\s|$)'
    return ($cmd -match $lp -and $cmd -match $pp -and $cmd -match '(?i)(?:^|\s)"?serve"?(?=\s|$)')
}
function Verified-Listener([int]$id){
    $p=Get-CimInstance Win32_Process -Filter "ProcessId=$id"
    if(!(Test-Command $p)){throw 'Port 8000 listener does not match existing Campus Walk launcher/profile. Not stopped.'}
    if($p.ExecutablePath -eq $Python){return $p}
    $base=(& $Python -I -B -c 'import sys; print(sys._base_executable)'|Out-String).Trim()
    if($LASTEXITCODE -ne 0 -or !$base -or $p.ExecutablePath -ne $base){throw 'Unverified Python listener.'}
    $parent=Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ParentProcessId)"
    if(!$parent -or $parent.ExecutablePath -ne $Python -or !(Test-Command $parent) -or $parent.CreationDate -gt $p.CreationDate){throw 'Unverified virtual-environment launcher.'}
    return $p
}
function Test-Health([string]$address){
    try{$h=Invoke-RestMethod -Uri "http://${address}:8000/local-health055/" -TimeoutSec 3 -MaximumRedirection 0;return ($h.service -eq 'campus-walk-local' -and $h.status -eq 'ok')}catch{return $false}
}
function Stop-VerifiedServer {
    $ids=@(Listeners)
    if($ids.Count -eq 0){return}
    if($ids.Count -ne 1){throw 'Multiple port 8000 listeners. Nothing stopped.'}
    $p=Verified-Listener ([int]$ids[0])
    if(!(Test-Health '127.0.0.1')){throw 'Existing Campus Walk health check failed. Nothing stopped.'}
    $now=@(Listeners)
    if($now.Count -ne 1 -or $now[0] -ne $p.ProcessId){throw 'Listener changed during verification.'}
    $again=Verified-Listener ([int]$now[0])
    if($again.CreationDate -ne $p.CreationDate){throw 'Listener identity changed.'}
    Stop-Process -Id $p.ProcessId -ErrorAction Stop
    $deadline=(Get-Date).AddSeconds(20)
    while(@(Listeners).Count){if((Get-Date) -ge $deadline){throw 'Port 8000 did not become free.'};Start-Sleep -Milliseconds 500}
}
function Start-VerifiedServer([string]$tag,[string]$address){
    if(@(Listeners).Count){throw 'Port 8000 already occupied. No duplicate backend started.'}
    $wrapper=Join-Path $PSScriptRoot 'bounded_server_output_r123.py'
    $diag=Join-Path $Runtime 'server-diagnostics-r123'
    $token=[guid]::NewGuid().ToString('N')
    $drainDeadline=(Get-Date).AddSeconds(30)
    while(Test-Path -LiteralPath (Join-Path $diag 'active.lock')){if((Get-Date) -ge $drainDeadline){throw 'Previous diagnostic writer requires review.'};Start-Sleep -Milliseconds 250}
    if(!(Test-Path -LiteralPath $wrapper -PathType Leaf)){throw 'Bounded diagnostics wrapper missing.'}
    $lh=(Get-FileHash -LiteralPath $Launcher -Algorithm SHA256).Hash
    $ph=(Get-FileHash -LiteralPath $Profile -Algorithm SHA256).Hash
    @{directory=$diag;token=$token} | ConvertTo-Json -Compress | Set-Content -LiteralPath (Join-Path $Work "$tag.pointer.json") -Encoding UTF8
    $argsText='-I -B "{0}" "{1}" "{2}" {3} {4} "{5}" {6}' -f $wrapper,$Launcher,$Profile,$lh,$ph,$diag,$token
    $proc=Start-Process -FilePath $Python -ArgumentList $argsText -WorkingDirectory (Join-Path $Root 'backend') -WindowStyle Hidden -PassThru
    $deadline=(Get-Date).AddSeconds(120)
    while((Get-Date) -lt $deadline){
        if($proc.HasExited){throw 'Backend launcher exited. Inspect local runtime logs.'}
        if((Test-Health '127.0.0.1') -and (Test-Health $address)){
            $ids=@(Listeners);if($ids.Count -ne 1){throw 'Ambiguous restarted listener.'};$null=Verified-Listener ([int]$ids[0]);return
        }
        Start-Sleep -Seconds 2
    }
    throw 'Backend did not pass health checks on loopback and requested LAN address.'
}

$ids=@(Listeners)
if($ids.Count -ne 1){throw 'Expected one verified running local backend. No changes made.'}
$null=Verified-Listener ([int]$ids[0])
if(!(Test-Health '127.0.0.1') -or !(Test-Health $LocalIP)){throw 'Existing backend health check failed. No changes made.'}
& powershell.exe @ArgsList
if($LASTEXITCODE -ne 0){throw 'R10 installation failed. See native report. Existing LAN reconciliation unchanged.'}
if(Test-Path -LiteralPath $Lock){throw 'Installation returned success but maintenance lock remains. Backend not restarted.'}
New-Item -ItemType Directory -Path $Work|Out-Null
# Reload only the verified existing backend after the installer completes.
try {
    Stop-VerifiedServer
    Start-VerifiedServer 'installed-source' $LocalIP
} catch {
    throw ('Source installation succeeded, but backend reload/health verification failed. Preserve backup and APK; see local runtime logs: '+$Work)
}
Write-Host 'R10 INSTALLATION AND BACKEND HEALTH CHECKS PASSED' -ForegroundColor Green
Write-Host "Phone API: http://${LocalIP}:8000"
Write-Host 'Install the new Desktop APK as an update. Do not uninstall.'
