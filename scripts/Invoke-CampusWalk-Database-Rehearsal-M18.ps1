[CmdletBinding()]
param(
  [Parameter(Mandatory=$true)][string]$Database,
  [Parameter(Mandatory=$true)][string]$BackendRoot,
  [Parameter(Mandatory=$true)][string]$PythonPath,
  [Parameter(Mandatory=$true)][string]$EvidenceDirectory,
  [string]$EffectiveDatabaseProof='',
  [string]$TargetRoot='',
  [switch]$SnapshotRestoreOnly
)
$ErrorActionPreference='Stop'; Set-StrictMode -Version Latest
$Db=(Resolve-Path -LiteralPath $Database).Path
$Backend=(Resolve-Path -LiteralPath $BackendRoot).Path
$Python=(Resolve-Path -LiteralPath $PythonPath).Path
$Tool=Join-Path $PSScriptRoot 'database_recovery_m18.py'
if(!(Test-Path -LiteralPath $Tool -PathType Leaf)){throw 'M18 database recovery source missing.'}
if(Test-Path -LiteralPath $EvidenceDirectory){throw 'Evidence directory already exists; refusing to overwrite.'}
$argsList=@('-B',$Tool,'--source-db',$Db,'--backend-root',$Backend,'--evidence-dir',$EvidenceDirectory,'--python',$Python)
if($EffectiveDatabaseProof){$Proof=(Resolve-Path -LiteralPath $EffectiveDatabaseProof).Path;if(!$TargetRoot){throw 'TargetRoot is required with effective database proof.'};$Target=(Resolve-Path -LiteralPath $TargetRoot).Path;$argsList+=@('--effective-db-proof',$Proof,'--target',$Target)}
if($SnapshotRestoreOnly){$argsList+='--no-migrate'}
& $Python @argsList
if($LASTEXITCODE -ne 0){throw 'M18 isolated database snapshot/migration/restore rehearsal failed. Original database was not modified.'}
$Report=Join-Path $EvidenceDirectory 'database-recovery-evidence.json'
if(!(Test-Path -LiteralPath $Report -PathType Leaf)){throw 'M18 database recovery evidence was not created.'}
$EvidenceHash=(Get-FileHash -LiteralPath $Report -Algorithm SHA256).Hash.ToLowerInvariant()
Write-Host "M18 DATABASE REHEARSAL PASSED. Evidence SHA-256: $EvidenceHash" -ForegroundColor Green
Write-Host 'This is rehearsal evidence only; it does not authorize installation or production.' -ForegroundColor Yellow
