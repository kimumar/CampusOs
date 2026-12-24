"""Explicit host-only preparation; no daemon, activation, deployment or app mutation.
Reuses the pinned Windows runtime and model stage verifier. Existing prepared
bundles are rehashed; interrupted staging never replaces an active store.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import subprocess

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from cwic.local_model_identity_r127 import digest, file_digest, read_json
from cwic.model_identity_r180 import checked_bundle, PUBLISHED_MANIFEST_PREFIX
from cwic.model_stage_r182 import stage
from cwic.worker_lock_m07 import file_cycle_lock
from managed_ollama_r131 import arch_for, provision, unlinked, VERSION


def checked_root(root):
    root=unlinked(root)
    if not root.is_absolute() or not root.is_dir() or root.resolve().is_relative_to(ROOT.resolve()) or ROOT.resolve().is_relative_to(root.resolve()):
        raise ValueError('Existing private host directory outside application tree required')
    if os.name=='posix' and root.stat().st_mode & 0o077:
        raise ValueError('Private host directory required')
    return root


def ram_bytes():
    if os.name=='nt':
        import ctypes
        class Memory(ctypes.Structure):
            _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(n,ctypes.c_ulonglong) for n in ('total','available','page_total','page_available','virtual_total','virtual_available','extended_available')]
        value=Memory(); value.length=ctypes.sizeof(value)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(value)):
            raise OSError('Cannot read host memory')
        return value.total
    return os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES')


def preflight(root):
    if platform.system()!='Windows' or sys.version_info < (3,11):
        raise ValueError('Pinned Windows host and Python 3.11+ required; no student provisioning')
    arch=arch_for(platform.machine())
    if ram_bytes()<8*1024**3:
        raise ValueError('Host below conservative 8 GiB preparation threshold; actual capacity requires M47B')
    return arch


def verify_windows_acl(root):
    # Same owner/SYSTEM rule as Invoke-CampusWalk-ManagedAI-R130.ps1.
    system=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    command=r"""$ErrorActionPreference='Stop';$root=$env:CW_PREPARE_ROOT
$allowed=@([Security.Principal.WindowsIdentity]::GetCurrent().User.Value,'S-1-5-18')
$items=@(Get-Item -LiteralPath $root)+@(Get-ChildItem -LiteralPath $root -Force -Recurse)
foreach($item in $items){
 if($item.Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Linked staging path refused'}
 $acl=Get-Acl -LiteralPath $item.FullName
 if($item.FullName -eq $root -and !$acl.AreAccessRulesProtected){throw 'Protect staging ACL'}
 if($acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -notin $allowed){throw 'Untrusted owner'}
 foreach($ace in $acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])){
  if($ace.AccessControlType -eq 'Allow' -and $ace.IdentityReference.Value -notin $allowed){throw 'Non-owner access'}
 }
}"""
    if not system.is_absolute() or not system.is_file():raise ValueError('Windows ACL verifier unavailable')
    subprocess.run([str(system),'-NoProfile','-NonInteractive','-Command',command],env={**os.environ,'CW_PREPARE_ROOT':str(root)},check=True,timeout=120,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


def prepare(root, source, manifest_sha, *, reviewed=False, acquire_runtime=False):
    if reviewed is not True or type(acquire_runtime) is not bool:
        raise ValueError('Explicit independent artifact review required')
    root=checked_root(root); source=unlinked(source)
    sha=digest(manifest_sha)
    if not sha.startswith(PUBLISHED_MANIFEST_PREFIX):
        raise ValueError('Full reviewed publisher manifest SHA-256 required')
    arch=preflight(root)
    verify_windows_acl(root)
    if source.resolve().is_relative_to(root.resolve()) or root.resolve().is_relative_to(source.resolve()):
        raise ValueError('Separate model acquisition and staging storage required')
    with file_cycle_lock(unlinked(root/'.cw-provision.lock')) as locked:
        if not locked:raise ValueError('Another host preparation is active')
        return _prepare_locked(root,source,sha,arch,acquire_runtime)


def _prepare_locked(root,source,sha,arch,acquire_runtime):
    # Verify before any runtime acquisition. No network access to model registry.
    source_receipt=checked_bundle(source,sha)
    from managed_ollama_r131 import PINS
    archive=root/f'ollama-windows-{arch}.zip'
    if not archive.exists() and not acquire_runtime:
        raise ValueError('Pinned runtime archive not present; explicit acquisition permission required')
    if archive.exists() and file_digest(unlinked(archive))!=PINS[arch][0]:
        raise ValueError('Runtime archive identity mismatch')
    # Existing runtime provisioner verifies full archive and extraction tree.
    class Offline:
        def open(self,*args,**kwargs):raise ValueError('Runtime acquisition not authorized')
    destination=unlinked(root/f'qwen35-{sha}-{VERSION}-{arch}')
    _,download_cap,unpack_cap=PINS[arch]
    free_needed=(0 if archive.exists() else download_cap)+(0 if (root/f'ollama-{VERSION}-{arch}').exists() else unpack_cap)+(0 if destination.exists() else source_receipt['total_bytes'])+710_000_000
    if shutil.disk_usage(root).free<free_needed:raise ValueError('Insufficient combined runtime/model staging disk')
    runtime=provision(root,arch,opener=None if acquire_runtime else Offline())
    if destination.exists():
        receipt,_=read_json(unlinked(destination/'STAGING_RECEIPT.json'))
        actual=checked_bundle(destination/'models',sha)
        actual.update(runtime_sha256=runtime['runtime_sha256'],runtime_version_declared=VERSION,runtime_compatibility_verified=False,quality_verified=False,activation=False)
        if receipt!=actual:
            raise ValueError('Existing prepared bundle receipt mismatch; review rather than overwrite')
        return actual
    return stage(source,destination,expected_manifest=sha,executable=runtime['ollama_executable'],expected_runtime=runtime['runtime_sha256'],runtime_version=VERSION,reviewed=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('root','source','manifest-sha256'):parser.add_argument('--'+name,required=True)
    parser.add_argument('--independent-artifact-review',action='store_true')
    parser.add_argument('--acquire-pinned-runtime',action='store_true')
    a=parser.parse_args()
    try:
        print(json.dumps(prepare(a.root,a.source,a.manifest_sha256,reviewed=a.independent_artifact_review,acquire_runtime=a.acquire_pinned_runtime),indent=2,sort_keys=True))
    except (ValueError,OSError,RuntimeError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        parser.exit(2,'Provisioning refused: '+type(exc).__name__+' — '+str(exc)+'\n')

if __name__=='__main__':main()
