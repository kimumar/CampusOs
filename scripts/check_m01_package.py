"""Read-only validation of cumulative release manifest contracts.
No execution of application code, database, installer or provider calls.
"""
import hashlib,json,sys
from pathlib import Path


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def load(root,name):
    def strict(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('Duplicate JSON key')
            result[key]=value
        return result
    return json.loads((root/name).read_text(encoding='utf-8'),object_pairs_hook=strict)


def path_for(root,name):
    if not isinstance(name,str) or not name or '\\' in name or ':' in name or name.startswith('/') or any(x in ('','.','..') for x in name.split('/')):raise ValueError('Unsafe manifest path')
    p=root/name
    if not p.is_file() or any(x.is_symlink() for x in [p,*p.parents] if x!=root.parent):raise ValueError('Missing or linked package path')
    return p


def check(root):
    root=Path(root).resolve()
    base=load(root,'BASELINE_SOURCE_SHA256.json');candidate=load(root,'CANDIDATE_SOURCE_SHA256.json');patch=load(root,'PATCH_MANIFEST.json');package=load(root,'PACKAGE_CONTENT_SHA256.json')
    if not isinstance(base,dict) or not isinstance(candidate,dict) or not set(base)<=set(candidate):raise ValueError('Baseline deletion or invalid inventory')
    if patch.get('version')!=1 or not isinstance(patch.get('files'),list):raise ValueError('Installer patch version or inventory mismatch')
    expected={name:{'path':name,'action':'replace' if name in base else 'add','baseline_sha256':base.get(name,''),'candidate_sha256':sha} for name,sha in candidate.items() if base.get(name)!=sha}
    actual={}
    for row in patch['files']:
        if not isinstance(row,dict) or row.get('path') in actual:raise ValueError('Duplicate or invalid patch row')
        actual[row['path']]=row
    if actual!=expected:raise ValueError('Cumulative patch does not match exact source inventories')
    if not set(candidate)<=set(package):raise ValueError('Source not included in package inventory')
    all_files={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
    if all_files!=set(package)|{'PACKAGE_CONTENT_SHA256.json'}:raise ValueError('Unlisted package content or missing entry')
    for name,sha in package.items():
        if digest(path_for(root,name))!=sha:raise ValueError('Package hash mismatch: '+name)
    for name,sha in candidate.items():
        if package[name]!=sha:raise ValueError('Source hash mismatch: '+name)
    return {'baseline_entries':len(base),'candidate_entries':len(candidate),'patch_entries':len(expected),'package_entries':len(package),'installation_authorized':False}


if __name__=='__main__':
    try:print(json.dumps(check(Path(sys.argv[1])),indent=2))
    except (ValueError,OSError,IndexError) as e:print(str(e),file=sys.stderr);raise SystemExit(2)
