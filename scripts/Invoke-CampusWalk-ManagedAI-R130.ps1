[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Python,[Parameter(Mandatory=$true)][string]$Package,[Parameter(Mandatory=$true)][string]$Run,[Parameter(Mandatory=$true)][string]$Target,[Parameter(Mandatory=$true)][string]$ArchiveSHA256,[switch]$PrepareReviewedBundle,[string]$ReviewedModelsDirectory="",[string]$ReviewedManifestSHA256="",[switch]$AcquirePinnedRuntime)
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
$helper=Join-Path $Package 'scripts\managed_ai_install_r130.py'
$argsList=@('-B',$helper,'--package',$Package,'--run',$Run,'--target',$Target,'--sha256',$ArchiveSHA256.ToLowerInvariant())
$root=(& $Python @argsList --print-directory|Out-String).Trim()
if($LASTEXITCODE -ne 0 -or !$root){throw 'Private AI directory determination failed'}
if($PrepareReviewedBundle){
    if($ReviewedManifestSHA256 -cnotmatch '^[a-f0-9]{64}$' -or !$ReviewedModelsDirectory){throw 'Reviewed full manifest and source directory required'}
    $prepare=Join-Path $Package 'scripts\provision_qwen35_r276.py'
    $prepareArgs=@('-B',$prepare,'--root',$root,'--source',$ReviewedModelsDirectory,'--manifest-sha256',$ReviewedManifestSHA256,'--independent-artifact-review')
    if($AcquirePinnedRuntime){$prepareArgs+='--acquire-pinned-runtime'}
    & $Python @prepareArgs
    if($LASTEXITCODE -ne 0){throw 'Reviewed bundle preparation failed; active application unchanged'}
    return
}
if(!(Test-Path -LiteralPath (Join-Path $root 'managed-plan.json') -PathType Leaf)){return '{"status":"not_configured","live_activation_observed":false}'}
$identity=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$allowed=@($identity,'S-1-5-18')
# Every plan/evidence path is owner/SYSTEM-only. No ACL change to other apps.
$items=@(Get-Item -LiteralPath $root)+@(Get-ChildItem -LiteralPath $root -Force -Recurse)
foreach($item in $items){
    if($item.Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Linked AI evidence refused'}
    $acl=Get-Acl -LiteralPath $item.FullName
    if($item.FullName -eq $root -and !$acl.AreAccessRulesProtected){throw 'Protect private AI root ACL before staging'}
    if($acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -notin $allowed){throw 'Untrusted AI evidence owner'}
    foreach($ace in $acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])){
        if($ace.AccessControlType -eq 'Allow' -and $ace.IdentityReference.Value -notin $allowed){throw 'AI evidence has non-owner access'}
    }
}
& $Python @argsList
if($LASTEXITCODE -ne 0){throw 'AI acceptance workflow rejected; inspect private evidence without repeating cutover'}
