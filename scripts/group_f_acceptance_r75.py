"""Read-only exact-candidate commercial acceptance validator. Never installs or enables settings."""
import argparse, hashlib, json, sys
from pathlib import Path
# The package inventory is exact; importing the validator must not mutate it.
sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from accounts.group_f_rules_r75 import GROUPS,CHECKS,envelope


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def strict_json(path,limit=2_000_000):
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=limit:raise ValueError('Missing or oversized evidence JSON')
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ValueError('Duplicate evidence JSON key')
            result[key]=value
        return result
    return json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=pairs)


def source_blockers(package):
    report=strict_json(package/'VALIDATION_REPORT.json')
    return [key for key in (*GROUPS,'source_complete') if report.get(key) is not True]


def inspect(package,evidence=None):
    from check_m01_package import check
    package=Path(package);check(package)
    blockers=source_blockers(package)
    candidate=sha(package/'CANDIDATE_SOURCE_SHA256.json')
    result={'candidate_manifest_sha256':candidate,'source_blockers':blockers,'required_checks':list(CHECKS),'evidence_verified':False,'installation_authorized':False,'production_authorized':False}
    if evidence is None or blockers:return result
    evidence=Path(evidence)
    if evidence.is_symlink() or not evidence.is_dir() or package.resolve() in (evidence.resolve(),*evidence.resolve().parents):raise ValueError('Use a separate private evidence directory')
    receipt=evidence/'group-f-acceptance.json'
    if receipt.is_symlink() or not receipt.is_file():raise ValueError('Missing regular acceptance receipt')
    data=strict_json(receipt,65536);envelope(data,candidate)
    seen_names={'group-f-acceptance.json'}|{x.casefold()+'.json' for x in CHECKS}
    seen_hashes={sha(receipt)}|{row['sha256'] for row in data['checks'].values()}
    for name,row in data['checks'].items():
        artifact=evidence/row['artifact']
        if artifact.is_symlink() or not artifact.is_file() or sha(artifact)!=row['sha256']:raise ValueError('Changed evidence: '+name)
        item=strict_json(artifact)
        if not isinstance(item,dict) or item.get('check')!=name or item.get('candidate_manifest_sha256')!=candidate or item.get('passed') is not True or item.get('reviewed') is not True:raise ValueError('Incorrect evidence binding: '+name)
        underlying=item.get('underlying_artifacts')
        if not isinstance(underlying,list) or not underlying:raise ValueError('Underlying logs required: '+name)
        for log in underlying:
            if not isinstance(log,dict) or set(log)!={'name','sha256'}:raise ValueError('Invalid underlying evidence entry')
            leaf=log['name']
            if not isinstance(leaf,str) or not leaf or len(leaf)>180 or leaf in ('.','..') or leaf.rstrip(' .')!=leaf or any(c in leaf for c in '/\\:') or any(ord(c)<32 for c in leaf) or leaf.casefold() in seen_names:raise ValueError('Unsafe evidence name')
            seen_names.add(leaf.casefold());path=evidence/leaf
            if log['sha256'] in seen_hashes:raise ValueError('Reused evidence contents')
            seen_hashes.add(log['sha256'])
            if path.is_symlink() or not path.is_file() or not path.stat().st_size or sha(path)!=log['sha256']:raise ValueError('Missing or changed underlying evidence')
    result['evidence_verified']=True;result['receipt_sha256']=sha(receipt)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--package',type=Path,required=True);p.add_argument('--evidence',type=Path);a=p.parse_args()
    try:
        result=inspect(a.package,a.evidence);print(json.dumps(result,indent=2));sys.exit(0 if result['evidence_verified'] else 2)
    except (ValueError,TypeError,KeyError,OSError,RuntimeError) as exc:
        print(json.dumps({'error':str(exc),'installation_authorized':False,'production_authorized':False}));sys.exit(2)
