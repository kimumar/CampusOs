[CmdletBinding(SupportsShouldProcess=$true)]
param([string]$TaskName='CampusWalk-HostSupervisor-M17')
$ErrorActionPreference='Stop'; Set-StrictMode -Version Latest
if($env:OS -ne 'Windows_NT'){throw 'Windows Task Scheduler required.'}
$Task=Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if(!$Task){Write-Host 'M17 host supervisor task is not registered.';return}
if($PSCmdlet.ShouldProcess($TaskName,'Unregister Campus Walk host supervisor')){
  Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
  Write-Host 'M17 host supervisor task unregistered. Existing database lease expires naturally; it is not force-cleared.'
}
