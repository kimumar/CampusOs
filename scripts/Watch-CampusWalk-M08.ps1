[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$TargetRoot,[ValidateRange(15,300)][int]$IntervalSeconds=60,[switch]$Loop)
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
. (Join-Path $PSScriptRoot 'Managed-CampusWalk-Server-M08.ps1')
$TargetRoot=(Resolve-Path -LiteralPath $TargetRoot).Path
$profile=Get-CWManagedServerProfile $TargetRoot
$names=@{'CampusWalk-CampusGigs-Daily'='Run-CampusGigs-Daily.ps1';'CampusWalk-CampusGigs-Weekly'='Run-CampusGigs-Weekly.ps1';'CampusWalk-CWIC-Autopilot'='Run-CampusWalk-Autopilot.ps1'}
do {
    $maintenance=Test-Path -LiteralPath (Join-Path $profile.Runtime 'maintenance.lock')
    $server='unverified';$rows=@()
    if(!$maintenance){
        try {$p=Get-CWVerifiedServerListener $profile;if(!$p){$server='not_listening'}elseif(Test-CWManagedServerHealth '127.0.0.1'){$server='verified_healthy'}else{$server='verified_listener_health_failed'}}catch{$server='unverified'}
    }else{$server='maintenance'}
    foreach($name in $names.Keys){
        $tasks=@(Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue)
        $status='unverified';$last=$null;$next=$null
        if($tasks.Count -eq 0){$status='missing'}
        elseif($tasks.Count -eq 1){
            $task=$tasks[0];$actions=@($task.Actions);$script=Join-Path (Join-Path $TargetRoot 'scripts') $names[$name]
            $escaped=[regex]::Escape($script)
            $pattern='(?i)^\s*(?:(?:-NoProfile|-NonInteractive|-NoLogo|-ExecutionPolicy\s+Bypass)\s+)*-File\s+(?:"'+$escaped+'"|'+$escaped+')\s*$'
            if($actions.Count -eq 1 -and [IO.Path]::GetFileName([string]$actions[0].Execute) -ieq 'powershell.exe' -and [string]$actions[0].Arguments -match $pattern){
                $status=[string]$task.State;$info=Get-ScheduledTaskInfo -TaskName $name -TaskPath $task.TaskPath;$last=$info.LastRunTime;$next=$info.NextRunTime
            }
        }
        $rows+=@{name=$name;status=$status;last=$last;next=$next}
    }
    [ordered]@{observed_at=(Get-Date).ToUniversalTime().ToString('o');maintenance=$maintenance;server=$server;tasks=$rows;mutations=0}|ConvertTo-Json -Depth 4 -Compress
    if($Loop){Start-Sleep -Seconds $IntervalSeconds}
}while($Loop)
