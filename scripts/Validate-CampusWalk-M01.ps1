[CmdletBinding()]
param([string]$TargetRoot = '', [string]$ReferenceAPK = '', [string]$LocalIP = '', [string]$DartDefinesFile = '')
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
# This is deliberately validation only. The underlying runner refuses live M01 installation.
& (Join-Path $PSScriptRoot 'Install-CampusWalk-05611B.ps1') -TargetRoot $TargetRoot -ReferenceAPK $ReferenceAPK -LocalIP $LocalIP -DartDefinesFile $DartDefinesFile -ValidateOnly
