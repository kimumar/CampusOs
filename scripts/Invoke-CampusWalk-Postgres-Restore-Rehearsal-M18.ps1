[CmdletBinding()]
param(
  [Parameter(Mandatory=$true)][string]$EncryptedBackup,
  [Parameter(Mandatory=$true)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$ExpectedCiphertextSHA256,
  [Parameter(Mandatory=$true)][ValidatePattern('^postgres@sha256:[a-f0-9]{64}$')][string]$ReviewedPostgresImage,
  [Parameter(Mandatory=$true)][string]$EvidenceDirectory
)
$ErrorActionPreference='Stop'; Set-StrictMode -Version Latest
if($env:OS -ne 'Windows_NT'){throw 'Windows/WSL invocation required.'}
$Archive=(Resolve-Path -LiteralPath $EncryptedBackup).Path
$Actual=(Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash
if($Actual -ine $ExpectedCiphertextSHA256){throw 'Encrypted backup fingerprint mismatch.'}
if(Test-Path -LiteralPath $EvidenceDirectory){throw 'Evidence directory already exists; refusing to overwrite.'}
New-Item -ItemType Directory -Path $EvidenceDirectory | Out-Null
$Wsl=(Get-Command wsl.exe -ErrorAction SilentlyContinue)
if(!$Wsl){throw 'WSL is unavailable; PostgreSQL restore rehearsal cannot run.'}
$WslArchive=(& wsl.exe wslpath -a $Archive).Trim()
if($LASTEXITCODE -ne 0 -or !$WslArchive){throw 'Could not map encrypted backup into WSL.'}
$WslScript=(& wsl.exe wslpath -a (Join-Path $PSScriptRoot 'disaster-restore-rehearsal-m08.sh')).Trim()
if($LASTEXITCODE -ne 0 -or !$WslScript){throw 'Could not map isolated restore rehearsal script into WSL.'}
# The shell script uses a pre-provisioned image by digest, no image pull, network,
# host mount or production credential. All restore writes stay in a disposable container.
$QuotedScript="'"+$WslScript.Replace("'","'\''")+"'"
$QuotedArchive="'"+$WslArchive.Replace("'","'\''")+"'"
$Command='export CW_POSTGRES_REHEARSAL_IMAGE='+$ReviewedPostgresImage+'; bash '+$QuotedScript+' --isolated-rehearsal '+$QuotedArchive+' '+$ExpectedCiphertextSHA256.ToLowerInvariant()
$Output=@(& wsl.exe --exec bash -lc $Command 2>&1)
$ExitCode=$LASTEXITCODE
$OutputPath=Join-Path $EvidenceDirectory 'postgres-restore-output.txt'
[IO.File]::WriteAllLines($OutputPath,[string[]]($Output|ForEach-Object{$_.ToString()}),[Text.UTF8Encoding]::new($false))
if($ExitCode -ne 0){throw 'Isolated PostgreSQL restore rehearsal failed. No production database was modified.'}
$OutputText=Get-Content -LiteralPath $OutputPath -Raw
if($OutputText -notmatch 'Isolated restore finished\.' -or $OutputText -notmatch 'All recorded public table counts and sequence states match\.'){
  throw 'PostgreSQL restore transcript does not contain expected inventory and completion evidence.'
}
$OutputHash=(Get-FileHash -LiteralPath $OutputPath -Algorithm SHA256).Hash.ToLowerInvariant()
$Evidence=[ordered]@{
  schema=1;passed=$true;archive_sha256=$ExpectedCiphertextSHA256.ToLowerInvariant()
  postgres_image=$ReviewedPostgresImage;output_file='postgres-restore-output.txt'
  output_sha256=$OutputHash;completed_at=[DateTimeOffset]::UtcNow.ToString('o')
  isolated_container=true;network_disabled=true;host_mounts=false;production_authorized=$false
}
$EvidencePath=Join-Path $EvidenceDirectory 'postgres-restore-evidence.json'
[IO.File]::WriteAllText($EvidencePath,($Evidence|ConvertTo-Json -Depth 5),[Text.UTF8Encoding]::new($false))
Write-Host "Isolated PostgreSQL restore rehearsal passed. Evidence: $EvidencePath" -ForegroundColor Green
Write-Host 'This does not authorize installation or production recovery.' -ForegroundColor Yellow
