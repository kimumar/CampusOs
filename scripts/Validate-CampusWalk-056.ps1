param(
  [Parameter(Mandatory=$true)][string]$ReviewedStage,
  [Parameter(Mandatory=$true)][string]$PackageRoot,
  [Parameter(Mandatory=$true)][string]$InstalledBaseline,
  [Parameter(Mandatory=$true)][string]$ReviewedPlan,
  [Parameter(Mandatory=$true)][string]$PackageManifestSHA256,
  [Parameter(Mandatory=$true)][string]$ReviewedPlanSHA256,
  [Parameter(Mandatory=$true)][string]$PythonExe,
  [Parameter(Mandatory=$true)][string]$FlutterVersion,
  [ValidateSet('Check','DebugAPK')][string]$Mode='Check',
  [string]$LocalIP='',
  [string]$ReferenceAPK='',
  [string]$AndroidBuildTools=''
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $ReviewedStage).Path
$scriptRoot=Split-Path -Parent $PSScriptRoot
if ($root -ne $scriptRoot) {throw 'Run this script from the reviewed isolated staging tree, not another checkout.'}
if ($FlutterVersion -notmatch '^\d+\.\d+\.\d+$') {throw 'Supply an exact reviewed Flutter version.'}
if (!(Test-Path -LiteralPath $PythonExe -PathType Leaf)) {throw 'Supply a trusted isolated Python executable with project dependencies installed.'}
$PythonExe=(Resolve-Path -LiteralPath $PythonExe).Path
function Invoke-Checked { param([string]$Exe,[string[]]$Arguments) & $Exe @Arguments; if ($LASTEXITCODE -ne 0) {throw "Validation failed: $Exe"} }
# Trust the separately extracted, SHA-256-verified package and independently
# reviewed plan, not merely the receipt in the candidate tree.
$PackageRoot=(Resolve-Path -LiteralPath $PackageRoot).Path
$InstalledBaseline=(Resolve-Path -LiteralPath $InstalledBaseline).Path
$ReviewedPlan=(Resolve-Path -LiteralPath $ReviewedPlan).Path
if ($PackageManifestSHA256 -notmatch '^[a-fA-F0-9]{64}$' -or $ReviewedPlanSHA256 -notmatch '^[a-fA-F0-9]{64}$') {throw 'Expected SHA-256 values required'}
if ((Get-FileHash -LiteralPath (Join-Path $PackageRoot 'PACKAGE_SHA256.json') -Algorithm SHA256).Hash -ne $PackageManifestSHA256) {throw 'Package manifest digest mismatch'}
if ((Get-FileHash -LiteralPath $ReviewedPlan -Algorithm SHA256).Hash -ne $ReviewedPlanSHA256) {throw 'Reviewed plan digest mismatch'}
Invoke-Checked $PythonExe @('-B',"$PackageRoot\source\scripts\reconcile_baseline056.py",$PackageRoot,$InstalledBaseline,'--verify-stage',$root,'--review',$ReviewedPlan)
Invoke-Checked $PythonExe @('-B',"$root\scripts\mobile_preflight056.py","$root\mobile",'--native')
Invoke-Checked $PythonExe @('-m','pip','check')
# The synthetic test entrypoint strips provider credentials and refuses live DB configuration.
$old=@{}; $vars=@{CW_CI_SYNTHETIC='1';DJANGO_DEBUG='1';DJANGO_SETTINGS_MODULE='config.settings';DATABASE_URL='sqlite:///:memory:'}
foreach($key in $vars.Keys){$old[$key]=[Environment]::GetEnvironmentVariable($key,'Process');[Environment]::SetEnvironmentVariable($key,$vars[$key],'Process')}
Push-Location "$root\backend"
try {Invoke-Checked $PythonExe @('-B','-m','cwic.ci_validate055n')}
finally {Pop-Location; foreach($key in $old.Keys){[Environment]::SetEnvironmentVariable($key,$old[$key],'Process')}}
$flutter=(Get-Command flutter -ErrorAction Stop).Source
$versionRaw=& $flutter --version --machine
if ($LASTEXITCODE -ne 0) {throw 'Flutter version lookup failed'}
$version=($versionRaw | Out-String | ConvertFrom-Json).frameworkVersion
if ($version -ne $FlutterVersion) {throw 'Flutter SDK version mismatch'}
Push-Location "$root\mobile"
try {
  Invoke-Checked $flutter @('pub','get','--enforce-lockfile')
  Invoke-Checked $flutter @('analyze')
  Invoke-Checked $flutter @('test')
  if ($Mode -eq 'Check') {Write-Host 'Local SQLite and Flutter checks passed; PostgreSQL, live staging, device, dependency vulnerability audit and production authorization still required.';return}
  Invoke-Checked $PythonExe @('-m','pip_audit')
  if (!$ReferenceAPK -or !$AndroidBuildTools) {throw 'Provide trusted existing APK and Android build-tools directory.'}
  $ReferenceAPK=(Resolve-Path -LiteralPath $ReferenceAPK).Path
  $AndroidBuildTools=(Resolve-Path -LiteralPath $AndroidBuildTools).Path
  $inspection=& $PythonExe -B "$root\scripts\apk_upgrade_check056.py" --reference $ReferenceAPK --build-tools $AndroidBuildTools --mode debug
  if ($LASTEXITCODE -ne 0) {throw 'Reference APK verification failed'}
  $reference=($inspection | Out-String | ConvertFrom-Json).reference
  if (!$reference.debuggable) {throw 'Reference is not a debug APK. Do not overwrite a release installation with a LAN debug build.'}
  $ips=@(Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred | Where-Object {$_.IPAddress -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' -and !$_.SkipAsSource})
  if (!$LocalIP) {
    $routes=@(Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue)
    $choices=@($ips | Where-Object {$routes.InterfaceIndex -contains $_.InterfaceIndex})
    if ($choices.Count -eq 1) {$LocalIP=$choices[0].IPAddress} elseif ($ips.Count -eq 1) {$LocalIP=$ips[0].IPAddress} else {throw 'Ambiguous private adapter; provide -LocalIP for phone-facing network.'}
  }
  if ($ips.IPAddress -notcontains $LocalIP) {throw 'IP is not assigned to an active private adapter'}
  $base="http://${LocalIP}:8000"
  $ready=Invoke-RestMethod -Uri "$base/local-readiness056/" -TimeoutSec 8 -MaximumRedirection 0
  if ($ready.service -ne 'campus-walk-local' -or $ready.release -ne '056.07R-regression1' -or $ready.status -ne 'ready') {throw 'Staging backend not ready or wrong candidate'}
  $number=[long]$reference.version_code+1
  if ($number -gt 2100000000) {throw 'Version code exhausted'}
  $apk="$root\mobile\build\app\outputs\flutter-apk\app-debug.apk"
  if (Test-Path -LiteralPath $apk) {throw 'Existing APK output; move it aside before building in staging.'}
  try {
    Invoke-Checked $flutter @('build','apk','--debug',"--build-number=$number","--dart-define=CW_APP_BUILD=$number","--dart-define=API_BASE_URL=$base")
    Invoke-Checked $PythonExe @('-B',"$root\scripts\apk_upgrade_check056.py",'--reference',$ReferenceAPK,'--candidate',$apk,'--build-tools',$AndroidBuildTools,'--mode','debug')
  } catch {
    if (Test-Path -LiteralPath $apk) { Move-Item -LiteralPath $apk -Destination "$apk.REJECTED" -ErrorAction Stop }
    throw 'APK verification failed; candidate rejected. Do not install.'
  }
  Write-Host "Compatible-under-checked-rules debug test APK: $apk. Confirm phone connectivity and installed APK identity independently. No installation or production authorization."
} finally {Pop-Location}
