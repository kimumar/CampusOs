"""Export exactly the verified candidate to a new private source-only checkout.
No Git push, credentials, installation, deployment or authorization.
"""
import argparse, hashlib, json, os, sys, tempfile
from pathlib import Path
from check_m01_package import check
from engineering_audit056 import audit, unsafe_path, PATTERNS
from verify_target05612 import read_manifest, _unsafe


def export(package, destination):
    package=Path(package).resolve(strict=True)
    destination=Path(destination).absolute()
    parent=destination.parent.resolve(strict=True)
    if parent!=destination.parent or any(_unsafe(p.lstat()) for p in (parent,*parent.parents)):
        raise ValueError('Linked destination parent')
    if destination.exists() or destination.is_symlink() or package==destination or package in destination.parents or destination in package.parents:
        raise ValueError('Expected a new separate destination')
    check(package)
    candidate=read_manifest(package/'CANDIDATE_SOURCE_SHA256.json')
    # Use private disposable staging; never touch existing trees.
    with tempfile.TemporaryDirectory(prefix='cw-source-export-',dir=parent) as tmp:
        tree=Path(tmp)/'source';tree.mkdir(mode=0o700)
        for name, expected in candidate.items():
            rel=Path(name)
            if unsafe_path(rel) or name.startswith('handoff/') or name.startswith('validation-evidence/'):
                raise ValueError('Private or historical path in candidate: '+name)
            content=(package/rel).read_bytes()
            if hashlib.sha256(content).hexdigest()!=expected or any(p.search(content) for p in PATTERNS.values()):
                raise ValueError('Source integrity or secret scan failed: '+name)
            dest=tree/rel;dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open('xb') as f:f.write(content)
        report=audit(tree)
        if report['findings']:raise ValueError('Export source audit failed')
        actual={p.relative_to(tree).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in tree.rglob('*') if p.is_file()}
        if actual!=candidate:raise ValueError('Export fingerprint mismatch')
        # Reserve destination atomically, then move each top-level entry into it.
        # A partial export is never reported as successful and is preserved for review.
        destination.mkdir(mode=0o700,exist_ok=False)
        for p in tree.iterdir():p.rename(destination/p.name)
    return {'source_files':len(candidate),'candidate_manifest_sha256':hashlib.sha256((package/'CANDIDATE_SOURCE_SHA256.json').read_bytes()).hexdigest(),'source_audit_findings':0,'python_lock_present':'backend/requirements-linux-x86_64.lock' in candidate,'installation_authorized':False,'production_authorized':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--package',required=True,type=Path);p.add_argument('--destination',required=True,type=Path);a=p.parse_args()
    try:print(json.dumps(export(a.package,a.destination),indent=2))
    except (ValueError,OSError) as e:print('Source export failed: '+str(e),file=sys.stderr);sys.exit(2)
