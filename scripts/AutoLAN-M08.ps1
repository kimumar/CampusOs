# Dot-source only. Discovery is read-only; private profile replacement is guarded.
$script:CWAutoLANHelper=Join-Path $PSScriptRoot 'autolan_m08.py'
function Get-CWPhysicalLANRows {
    $adapters=@(Get-NetAdapter -Physical -ErrorAction Stop | Where-Object {$_.Status -eq 'Up'})
    $rows=@()
    foreach($adapter in $adapters){
        $idx=$adapter.ifIndex
        $interface=@(Get-NetIPInterface -InterfaceIndex $idx -AddressFamily IPv4 -ErrorAction Stop | Where-Object {$_.ConnectionState -eq 'Connected'})
        if($interface.Count -ne 1){continue}
        $routes=@(Get-NetRoute -InterfaceIndex $idx -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Where-Object {$_.NextHop -ne '0.0.0.0'} | Sort-Object RouteMetric)
        $metric=1000000+[int]$interface[0].InterfaceMetric
        if($routes.Count){$metric=[int]$routes[0].RouteMetric+[int]$interface[0].InterfaceMetric}
        foreach($addr in @(Get-NetIPAddress -InterfaceIndex $idx -AddressFamily IPv4 -AddressState Preferred -ErrorAction SilentlyContinue | Where-Object {!$_.SkipAsSource -and $_.IPAddress -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)'})){
            $rows+=@{ip=[string]$addr.IPAddress;metric=$metric}
        }
    }
    return $rows
}
function Select-CWCurrentLAN($Profile,[string]$Requested='') {
    $rows=@(Get-CWPhysicalLANRows)
    $argsList=@('-B',$script:CWAutoLANHelper,'select','--old',$Profile.IP)
    if($Requested){$argsList+=@('--requested',$Requested)}
    $result=(ConvertTo-Json -InputObject $rows -Compress | & $Profile.Python @argsList | Out-String).Trim()
    if($LASTEXITCODE -ne 0 -or !$result){throw 'AutoLAN could not identify an active private IPv4 on a physical adapter.'}
    return $result
}
function Assert-CWLANAvailable([string]$Address){
    if(@(Get-CWPhysicalLANRows | Where-Object {$_.ip -eq $Address}).Count -lt 1){throw 'Network changed during acceptance; do not deliver an APK for a stale address.'}
}
function New-CWLANPlan($Profile,[string]$Run,[string]$Selected){
    $raw=@(& $Profile.Python -B $script:CWAutoLANHelper plan --profile $Profile.Profile --run $Run --old $Profile.IP --new $Selected --expected ($Profile.ProfileHash.ToLowerInvariant()))
    if($LASTEXITCODE -ne 0){throw 'AutoLAN private configuration plan failed.'}
    return [pscustomobject]@{Row=($raw -join "`n"|ConvertFrom-Json);Hash=(Get-FileHash -LiteralPath (Join-Path $Run 'lan-plan.json') -Algorithm SHA256).Hash.ToLowerInvariant()}
}
function Read-CWLANPlan($Profile,[string]$Run,$Receipt){
    if($Receipt.lan_plan_sha256 -notmatch '^[a-f0-9]{64}$' -or !$Receipt.local_ip){throw 'Missing APK LAN plan identity.'}
    $raw=@(& $Profile.Python -B $script:CWAutoLANHelper check --profile $Profile.Profile --run $Run --new $Receipt.local_ip --expected $Receipt.lan_plan_sha256)
    if($LASTEXITCODE -ne 0){throw 'AutoLAN recovery evidence failed.'}
    return [pscustomobject]@{Row=($raw -join "`n"|ConvertFrom-Json);Hash=$Receipt.lan_plan_sha256}
}
function Assert-CWLANPlan($Profile,[string]$Run,$Plan,$Receipt){
    if($Receipt.local_ip -ne $Plan.Row.new_ip -or $Receipt.lan_plan_sha256 -ne $Plan.Hash){throw 'APK LAN receipt mismatch.'}
    & $Profile.Python -B $script:CWAutoLANHelper check --profile $Profile.Profile --run $Run --new $Plan.Row.new_ip --expected $Plan.Hash --require-original | Out-Null
    if($LASTEXITCODE -ne 0){throw 'Original managed LAN configuration drift.'}
}
function Set-CWCommittedLAN($Profile,[string]$Run,$Plan,$Receipt,[string]$State){
    Assert-CWServerMaintenance $Profile $State
    if(@(Get-CWServerListeners).Count){throw 'No LAN profile mutation while a listener exists.'}
    $transaction=Get-Content -LiteralPath (Join-Path $Run 'backup\transaction.json') -Raw|ConvertFrom-Json
    if($transaction.phase -notin @('candidate_restart_intent','candidate_healthy','candidate_worker_resume_intent')){throw 'Candidate commit/restart intent required before LAN configuration.'}
    if($Receipt.local_ip -ne $Plan.Row.new_ip -or $Receipt.lan_plan_sha256 -ne $Plan.Hash){throw 'APK LAN receipt mismatch.'}
    Assert-CWLANAvailable $Receipt.local_ip
    & $Profile.Python -B $script:CWAutoLANHelper apply --profile $Profile.Profile --run $Run --new $Receipt.local_ip --expected $Plan.Hash | Out-Null
    if($LASTEXITCODE -ne 0){throw 'Committed LAN profile replacement failed; preserve recovery evidence.'}
    $updated=Get-CWManagedServerProfile $Profile.Root
    if($updated.ActiveHash -ne $Profile.ActiveHash -or $updated.LauncherHash -ne $Profile.LauncherHash -or $updated.ProfileHash -ine $Plan.Row.candidate_sha256 -or $updated.IP -ne $Receipt.local_ip){throw 'Updated LAN identity not verified.'}
    $null=Get-CWVerifiedLocalDatabase $updated
    return $updated
}
