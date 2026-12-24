"""Prepare an isolated verified replacement bundle without daemon launch or activation.
The caller supplies independently reviewed full artifact and runtime digests.
This is not an installer acceptance or a live compatibility test.
"""
import json,os,re,shutil,tempfile
from pathlib import Path
from .model_identity_r180 import checked_bundle, MANIFEST, validate_runtime_version, TOTAL_CAP
from .local_model_identity_r127 import digest,file_digest


def protected(path,*,existing=True):
    p=Path(path)
    if not p.is_absolute() or any(x.is_symlink() or (x.exists() and getattr(x.lstat(),'st_file_attributes',0)&0x400) for x in (p,*p.parents)) or (existing and not p.exists()):raise ValueError('Protected absolute path required')
    return p


def copy_bounded(src,dst,cap):
    size=src.stat().st_size
    if not 0<size<=cap:raise ValueError('Staged component size outside bounds')
    with src.open('rb') as inp,dst.open('xb') as out:
        remaining=size
        while remaining:
            chunk=inp.read(min(remaining,1024*1024))
            if not chunk:raise ValueError('Source component truncated during copy')
            out.write(chunk);remaining-=len(chunk)
        if inp.read(1):raise ValueError('Source component grew during copy')
        out.flush();os.fsync(out.fileno())


def stage(source,destination,*,expected_manifest,executable,expected_runtime,runtime_version,reviewed=False):
    if reviewed is not True:raise ValueError('Exact reviewed runtime required')
    validate_runtime_version(runtime_version)
    source=protected(source);destination=protected(destination,existing=False);parent=protected(destination.parent);executable=protected(executable)
    if not parent.is_dir() or destination.exists() or not executable.is_file() or source==destination or source in destination.parents or destination in source.parents:raise ValueError('Separate new staging destination required')
    if os.name=='posix' and parent.stat().st_mode&0o022:raise ValueError('Staging parent must be private')
    if file_digest(executable)!=digest(expected_runtime):raise ValueError('Runtime digest mismatch')
    receipt=checked_bundle(source,expected_manifest)
    if shutil.disk_usage(parent).free<receipt['total_bytes']+10_000_000:raise ValueError('Insufficient local staging space')
    root=Path(tempfile.mkdtemp(prefix='.qwen35-stage-',dir=parent))
    try:
        models=root/'models';models.mkdir(mode=0o700)
        for rel in [MANIFEST,*['blobs/sha256-'+row['sha256'] for row in receipt['blobs']]]:
            src=protected(source/rel);dst=models/rel;dst.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            copy_bounded(src,dst,65_536 if rel==MANIFEST else TOTAL_CAP)
            if os.name=='posix':dst.chmod(0o600)
        second=checked_bundle(models,expected_manifest)
        if second!=receipt or file_digest(executable)!=digest(expected_runtime):raise ValueError('Staging identity changed')
        receipt.update(runtime_sha256=digest(expected_runtime),runtime_version_declared=runtime_version,runtime_compatibility_verified=False,quality_verified=False,activation=False)
        with (root/'STAGING_RECEIPT.json').open('x',encoding='utf-8') as f:
            json.dump(receipt,f,indent=2,sort_keys=True);f.flush();os.fsync(f.fileno())
        # Explicit new directory only. No replacement of an active runtime or legacy store.
        if destination.exists():raise ValueError('Staging destination already exists')
        root.rename(destination)
        return receipt
    finally:
        if root.exists():shutil.rmtree(root)
