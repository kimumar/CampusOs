[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Archive,[Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$ExpectedSHA256,
 [Parameter(Mandatory=$true)][string]$PublicDartDefines,[Parameter(Mandatory=$true)][string]$BundletoolJar,
 [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$ExpectedBundletoolSHA256,
 [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$ExpectedUploadCertificateSHA256,
 [Parameter(Mandatory=$true)][ValidateRange(1,2100000000)][int]$BuildNumber,
 [Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
# This builds a signed candidate only; no Play upload or production authorization.
$Archive=(Resolve-Path -LiteralPath $Archive).Path
if((Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash -ine $ExpectedSHA256){throw 'Archive hash mismatch'}
foreach($name in @('CW_ANDROID_KEYSTORE','CW_ANDROID_STORE_PASSWORD','CW_ANDROID_KEY_ALIAS','CW_ANDROID_KEY_PASSWORD','CW_ANDROID_PREVIOUS_VERSION_CODE')){
 if([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($name,'Process'))){throw "Missing local signing setting: $name"}
}
if(!(Test-Path -LiteralPath $env:CW_ANDROID_KEYSTORE -PathType Leaf)){throw 'Existing reviewed keystore not found'}
if($BuildNumber -le [int]$env:CW_ANDROID_PREVIOUS_VERSION_CODE){throw 'Version code must increase'}
$PublicDartDefines=(Resolve-Path -LiteralPath $PublicDartDefines).Path
$BundletoolJar=(Resolve-Path -LiteralPath $BundletoolJar).Path
if((Get-FileHash -LiteralPath $BundletoolJar -Algorithm SHA256).Hash -ine $ExpectedBundletoolSHA256){throw 'Bundletool hash mismatch'}
$python=(Get-Command python -CommandType Application -ErrorAction Stop).Source
$flutter=(Get-Command flutter -CommandType Application -ErrorAction Stop).Source
$java=(Get-Command java -CommandType Application -ErrorAction Stop).Source
$keytool=(Get-Command keytool -CommandType Application -ErrorAction Stop).Source
$jarsigner=(Get-Command jarsigner -CommandType Application -ErrorAction Stop).Source
$run=Join-Path $env:LOCALAPPDATA ('CampusWalk-PlayCandidate-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run|Out-Null
$stage=Join-Path $run 'source'
function Checked($exe,$argv){& $exe @argv;if($LASTEXITCODE -ne 0){throw 'Release build/check failed; no AAB delivery'}}
Checked $python @('-B',(Join-Path $PSScriptRoot 'stage_m08.py'),'--archive',$Archive,'--sha256',$ExpectedSHA256,'--destination',$stage)
$check=Join-Path $stage 'scripts\release_android_m08.py'
$defines=Join-Path $run 'public-defines.json';Copy-Item -LiteralPath $PublicDartDefines -Destination $defines
Checked $python @('-B',$check,'defines',$defines)
Push-Location (Join-Path $stage 'mobile')
try{
 # Never resolve or replace the accepted lockfile during production build.
 Checked $flutter @('pub','get','--enforce-lockfile')
 Checked $flutter @('analyze')
 Checked $flutter @('test','--reporter','expanded')
 Checked $flutter @('build','appbundle','--release','--no-pub',"--build-number=$BuildNumber","--dart-define=CW_APP_BUILD=$BuildNumber","--dart-define-from-file=$defines")
}finally{Pop-Location}
Checked $python @('-B',(Join-Path $stage 'scripts\verify_target05612.py'),$stage,(Join-Path $stage 'CANDIDATE_SOURCE_SHA256.json'))
$aab=Join-Path $stage 'mobile\build\app\outputs\bundle\release\app-release.aab'
if(!(Test-Path -LiteralPath $aab -PathType Leaf)){throw 'Signed AAB missing'}
if((Get-FileHash -LiteralPath $BundletoolJar -Algorithm SHA256).Hash -ine $ExpectedBundletoolSHA256){throw 'Bundletool changed during build'}
Checked $java @('-jar',$BundletoolJar,'validate',"--bundle=$aab")
$xml=& $java -jar $BundletoolJar dump manifest "--bundle=$aab" --module=base
if($LASTEXITCODE -ne 0){throw 'Bundle manifest extraction failed'}
$manifest=Join-Path $run 'manifest.xml';[IO.File]::WriteAllText($manifest,($xml -join "`n"),[Text.UTF8Encoding]::new($false))
Checked $python @('-B',$check,'manifest',$manifest,'--version',"$BuildNumber")
$config=& $java -jar $BundletoolJar dump config "--bundle=$aab"
if($LASTEXITCODE -ne 0){throw 'Bundle configuration extraction failed'}
$configPath=Join-Path $run 'bundle-config.txt';[IO.File]::WriteAllText($configPath,($config -join "`n"),[Text.UTF8Encoding]::new($false))
Checked $python @('-B',(Join-Path $stage 'scripts\play_bundle_r77.py'),$aab,$configPath)
$verify=& $jarsigner '-J-Duser.language=en' '-J-Duser.country=US' -verify $aab 2>&1|Out-String
if($LASTEXITCODE -ne 0 -or $verify -notmatch 'jar verified\.' -or $verify -match 'unsigned entries'){throw 'AAB signature verification failed'}
$cert=& $keytool '-J-Duser.language=en' '-J-Duser.country=US' -printcert -jarfile $aab 2>&1|Out-String
if($LASTEXITCODE -ne 0){throw 'AAB certificate inspection failed'}
$certPath=Join-Path $run 'certificate.txt';[IO.File]::WriteAllText($certPath,$cert,[Text.UTF8Encoding]::new($false))
Checked $python @('-B',$check,'signer',$certPath,'--expected',$ExpectedUploadCertificateSHA256)
New-Item -ItemType Directory -Path $OutputDirectory -Force|Out-Null
$dest=Join-Path $OutputDirectory "CampusWalk-05612A-$BuildNumber.aab"
if(Test-Path -LiteralPath $dest){throw 'Refuse to overwrite an existing release artifact'}
$hash=(Get-FileHash -LiteralPath $aab -Algorithm SHA256).Hash
Copy-Item -LiteralPath $aab -Destination $dest
if((Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash -ne $hash){Remove-Item -LiteralPath $dest -Force;throw 'AAB delivery hash mismatch'}
# Local DEX inventory only; Play Console supplies actual optimization coverage.
Checked $python @('-B',(Join-Path $stage 'scripts\play_quality_r108.py'),$dest,($dest+'.dex-quality.json'))
Write-Host "Signed release candidate: $dest SHA-256: $hash. No Play submission or production authorization."
