"""Evidence-bound LOCAL installation permission, not production approval.
Called by the owner-invoked Windows coordinator after exact-package native acceptance.
All files are owner-local; no claim of remote attestation. No mutation of the target.
"""
import argparse,json,os,re,time
from pathlib import Path
from m01_install_transaction import sha
from verify_target05612 import read_manifest, read_validation_policy, verify, _stable_digest, _unsafe, validate_manifest, _no_duplicate_pairs


def inventory(package,target):
    package,target=Path(package),Path(target)
    manifest=package/'BASELINE_SOURCE_SHA256.json'
    report=verify(target,read_manifest(manifest),strict_inventory=True,validation_policy=read_validation_policy(manifest))
    if not report['expected_paths_match']:
        raise ValueError('Unexpected inventory or baseline drift; no live installation')
    return {r['path']:_stable_digest(target,r['path']) for r in report['legacy_files_requiring_live_reconciliation']}


def read_legacy(path):
    value=json.loads(Path(path).read_text(encoding='utf-8-sig'),object_pairs_hook=_no_duplicate_pairs)
    if value=={}:return value
    return validate_manifest(value)


def write_new(path,data):
    with Path(path).open('x',encoding='utf-8') as out:
        json.dump(data,out,sort_keys=True,indent=2);out.flush();os.fsync(out.fileno())


def regular(path):
    path=Path(path)
    if not path.is_file() or _unsafe(path.lstat()) or any(_unsafe(p.lstat()) for p in path.parents):
        raise ValueError('Unsafe local acceptance file')
    return path


def validate_receipt(package,target,receipt_path,archive_sha,*,fresh):
    package,target=Path(package),Path(target).resolve()
    receipt=json.loads(regular(receipt_path).read_text(encoding='utf-8-sig'))
    if (receipt.get('schema')!=2 or receipt.get('native_passed') is not True or receipt.get('archive_sha256')!=archive_sha
            or not re.fullmatch('[a-f0-9]{64}',archive_sha) or Path(receipt['target']).resolve()!=target
            or receipt['candidate_manifest_sha256']!=sha(package/'CANDIDATE_SOURCE_SHA256.json')
            or receipt.get('package_manifest_sha256')!=sha(package/'PACKAGE_CONTENT_SHA256.json')):
        raise ValueError('Native acceptance receipt does not match exact candidate')
    if fresh and not 0 <= time.time()-receipt['validated_epoch'] <= 7200:
        raise ValueError('Fresh native acceptance required')
    apk=regular(receipt['apk'])
    if sha(apk)!=receipt['apk_sha256'] or apk.stat().st_size<1048576:
        raise ValueError('Retained APK fingerprint or size mismatch')
    return receipt


def permit(package,target,run,archive_sha,*,scope="full"):
    if (Path(package)/"handoff/R56_NO_LIVE_CUTOVER.md").is_file():
        raise ValueError("R56 Group A acceptance incomplete; no live permit")
    from check_m01_package import check
    check(package)
    from release_gate_m18 import validate_native_receipt
    release_evidence = validate_native_receipt(package, run, archive_sha, target,scope=scope)
    run=Path(run).resolve();target=Path(target).resolve()
    if not re.fullmatch(r'CampusWalk-M08-Cutover-[a-f0-9]{32}',run.name):raise ValueError('Invalid private cutover directory')
    receipt=validate_receipt(package,target,run/'validation.json',archive_sha,fresh=True)
    approval=read_legacy(run/'legacy-approved.json')
    if approval!=inventory(package,target):raise ValueError('Legacy inventory drift after native acceptance')
    proof=json.loads(regular(run/'r10-database-proof.json').read_text(encoding='utf-8-sig'))
    if (proof.get('schema')!=1 or proof.get('verified') is not True or Path(proof['target']).resolve()!=target or
        proof.get('method')!='windows_restart_manager_and_loopback_readiness' or type(proof.get('listener_pid')) is not int or proof['listener_pid']<=0 or not 0<=time.time()-proof['verified_epoch']<=180):
        raise ValueError('Fresh effective R10 database evidence required')
    if target.stat().st_dev!=run.stat().st_dev:raise ValueError('Same-volume private archive required; no maintenance started')
    data={'schema':1,'archive_sha256':archive_sha,'target':str(target),'receipt_sha256':sha(run/'validation.json'),
          'legacy_sha256':sha(run/'legacy-approved.json'),'db_proof_sha256':sha(run/'r10-database-proof.json'),
          'release_readiness_sha256':release_evidence['receipt_sha256'],'acceptance_scope':scope,'owner_risk':release_evidence.get('owner_risk'),
          'candidate_manifest_sha256':receipt['candidate_manifest_sha256'],'package_manifest_sha256':receipt['package_manifest_sha256'],'local_installation_authorized':True,'production_authorized':False}
    write_new(run/'local-authorization.json',data)
    return data


def require_permit(package,target,run,*,fresh=False):
    if (Path(package)/"handoff/R56_NO_LIVE_CUTOVER.md").is_file():
        raise ValueError("R56 Group A acceptance incomplete; no live permit")
    from check_m01_package import check
    check(package)
    from release_gate_m18 import validate_native_receipt
    run=Path(run).resolve();target=Path(target).resolve()
    if not re.fullmatch(r'CampusWalk-M08-Cutover-[a-f0-9]{32}',run.name):raise ValueError('Invalid cutover directory')
    if os.name=='nt' and run.parent!=Path(os.environ['LOCALAPPDATA']).resolve():raise ValueError('Unexpected cutover directory')
    row=json.loads(regular(run/'local-authorization.json').read_text())
    if (row.get('schema')!=1 or row.get('local_installation_authorized') is not True or row.get('production_authorized') is not False or Path(row['target']).resolve()!=target or row['candidate_manifest_sha256']!=sha(Path(package)/'CANDIDATE_SOURCE_SHA256.json')):raise ValueError('Local authorization missing or mismatched')
    for key,name in [('receipt_sha256','validation.json'),('legacy_sha256','legacy-approved.json'),('db_proof_sha256','r10-database-proof.json')]:
        if row[key]!=sha(regular(run/name)):raise ValueError('Local authorization evidence changed: '+name)
    release_evidence=validate_native_receipt(package,run,row['archive_sha256'],target,scope=row.get('acceptance_scope','full'))
    if row.get('owner_risk')!=release_evidence.get('owner_risk'):raise ValueError('Owner-risk disclosure changed')
    if row.get('release_readiness_sha256')!=release_evidence['receipt_sha256']:raise ValueError('Release readiness evidence changed')
    receipt=validate_receipt(package,target,run/'validation.json',row['archive_sha256'],fresh=fresh)
    if row.get('package_manifest_sha256')!=receipt['package_manifest_sha256']:raise ValueError('Package manifest authorization mismatch')
    return row


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['inventory','permit','verify']);p.add_argument('--package',required=True,type=Path);p.add_argument('--target',required=True,type=Path);p.add_argument('--run',required=True,type=Path);p.add_argument('--archive-sha');p.add_argument('--scope',choices=('full','local_sqlite','local_sqlite_owner_risk'),default='full');a=p.parse_args()
    if os.name!='nt':raise RuntimeError('Windows owner-local execution required')
    if a.action=='inventory':
        rows=inventory(a.package,a.target);write_new(a.run/'legacy-approved.json',rows);print('Exact reviewed legacy paths to archive:',len(rows))
    elif a.action=='permit':print(json.dumps(permit(a.package,a.target,a.run,a.archive_sha,scope=a.scope)))
    else:print(json.dumps(require_permit(a.package,a.target,a.run)))
if __name__=='__main__':main()
