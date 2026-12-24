param([ValidateSet('Server','APK','Check')][string]$Mode='Check',[string]$LocalIP='')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$python=Join-Path $root 'backend\.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {throw 'Campus Walk Python environment missing'}
$ips=@(Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred | Where-Object { $_.IPAddress -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' -and $_.SkipAsSource -eq $false })
if (!$LocalIP) {
  $routes=@(Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Sort-Object RouteMetric)
  $selected=@($ips | Where-Object {$routes.InterfaceIndex -contains $_.InterfaceIndex})
  if ($selected.Count -eq 1) {$LocalIP=$selected[0].IPAddress}
  elseif ($ips.Count -eq 1) {$LocalIP=$ips[0].IPAddress}
  else { $ips | Format-Table InterfaceAlias,IPAddress; throw 'Multiple or no private IPv4 addresses. Run again with -LocalIP and the phone-facing adapter address.' }
}
if ($ips.IPAddress -notcontains $LocalIP) {throw 'IP must belong to an active private IPv4 adapter on this laptop'}
$base="http://${LocalIP}:8000"
Write-Host "Campus Walk local API: $base" -ForegroundColor Cyan
if ($Mode -eq 'Server') {
  if ($env:DATABASE_URL -or $env:CW_DB_HOST -or $env:CAMPUS_WALK_PRODUCTION_SECURITY -eq '1' -or ($env:DJANGO_SETTINGS_MODULE -and $env:DJANGO_SETTINGS_MODULE -ne 'config.settings')) {throw 'Refusing local LAN development against production configuration'}
  Push-Location (Join-Path $root 'backend')
  try {
    $env:DJANGO_DEBUG='1'
    $env:CW_LOCAL_EXPLICIT_HOSTS='1'
    $env:DJANGO_ALLOWED_HOSTS="127.0.0.1,localhost,$LocalIP"
    # Bind all local interfaces to retain the owner dashboard on localhost. Allowed hosts are explicit.
    & $python manage.py runserver 0.0.0.0:8000 --noreload
    if ($LASTEXITCODE -ne 0) {throw 'Django startup failed'}
  } finally {Pop-Location}
  exit
}
$health=Invoke-RestMethod -Uri "$base/local-health055/" -TimeoutSec 8 -MaximumRedirection 0
if ($health.service -ne 'campus-walk-local' -or $health.status -ne 'ok') {throw 'Wrong local backend'}
Write-Host "Local backend responds. Open $base/local-health055/ on your phone on the same trusted network before using the APK."
if ($Mode -eq 'Check') {exit}
throw 'Legacy unchecked APK generation disabled. Use Validate-CampusWalk-056.ps1 in a reviewed isolated staging tree with existing reference APK.'
