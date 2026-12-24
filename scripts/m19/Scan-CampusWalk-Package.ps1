[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$ExtractedPackage)
$ErrorActionPreference='Stop'
$Root=(Resolve-Path -LiteralPath $ExtractedPackage).Path
if(!(Test-Path -LiteralPath (Join-Path $Root 'PACKAGE_CONTENT_SHA256.json'))){throw 'Verified extracted release package required, not a live project.'}
$Python=(Get-Command python -ErrorAction Stop).Source
& $Python -B (Join-Path $Root 'handoff/verify_continuation.py')
if($LASTEXITCODE -ne 0){throw 'Package verification failed'}
$Docker=(Get-Command docker -ErrorAction Stop).Source
$Image='ghcr.io/gitleaks/gitleaks:v8.30.1@sha256:b109bc5f8f76a38196a3e413704fc5b9e3c32360bce4e4b603bd6f45b3721dbb'
& $Docker pull $Image
if($LASTEXITCODE -ne 0){throw 'Scanner image unavailable'}
& $Docker run --rm --network none --mount "type=bind,source=$Root,target=/repo,readonly" $Image dir --config /repo/.gitleaks.toml --redact=100 --no-banner --max-archive-depth 2 /repo
if($LASTEXITCODE -ne 0){throw 'Secret scan failed; review redacted results, rotate exposed credentials, do not install'}
Write-Host 'Gitleaks package scan passed; other release gates remain required.'
