"""Read-only independently verify final lifecycle receipt. Never repair or start services."""
import argparse,hashlib,json,re,os,stat
from pathlib import Path
from m01_install_transaction import sha
from recovery_inspector_m18 import regular
from check_m01_package import load

def verify(package,run,target,archive_sha):
    package=Path(package).resolve(strict=True);run=Path(run).resolve(strict=True);target=Path(target).resolve(strict=True)
    if not re.fullmatch('[a-f0-9]{64}',archive_sha):raise ValueError('Exact archive hash required')
    if os.name=='nt' and (run.parent!=Path(os.environ['LOCALAPPDATA']).resolve() or not re.fullmatch(r'CampusWalk-M08-Cutover-[a-f0-9]{32}',run.name)):raise ValueError('Private cutover identity required')
    def read(p):
        p=regular(p)
        if any(x.is_symlink() or getattr(x.lstat(),'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400) for x in p.parents):raise ValueError('Linked completion evidence refused')
        return json.loads(p.read_text(encoding='utf-8-sig'))
    receipt_path=run/'installation-completion.json';receipt=read(receipt_path);state=read(run/'backup/transaction.json')
    outcome=receipt.get('outcome');phase={'Success':'candidate_completed','RollbackVerified':'baseline_completed'}.get(outcome)
    if not phase or state.get('phase')!=phase or state.get('completion_receipt_sha256')!=sha(receipt_path):raise ValueError('Completion receipt and lifecycle journal disagree')
    if receipt.get('schema')!=1 or receipt.get('archive_sha256')!=archive_sha or not Path(receipt.get('target','')).is_absolute() or not os.path.samefile(receipt['target'],target) or not os.path.samefile(state['target'],target):raise ValueError('Completion identity mismatch')
    if receipt.get('production_authorized') is not False or receipt.get('physical_device_verified') is not False or receipt.get('local_installation_authorized') is not (outcome=='Success'):raise ValueError('Completion authorization mismatch')
    for field,leaf in [('worker_resume_sha256','worker-resume.json'),('worker_state_sha256','workers.json'),('maintenance_sha256','original-maintenance.json')]:
        p=run/leaf;read(p)
        if receipt.get(field)!=sha(p):raise ValueError('Completion evidence changed: '+leaf)
    if state.get('guard_fingerprints')!={'worker_state':receipt['worker_state_sha256'],'maintenance_lock':receipt['maintenance_sha256']}:raise ValueError('Original guard fingerprints differ')
    restored=read(run/'worker-resume.json')
    if restored.get('outcome')!=outcome or restored.get('worker_state_sha256')!=receipt['worker_state_sha256']:raise ValueError('Worker restoration outcome differs')
    manifest=load(package,'CANDIDATE_SOURCE_SHA256.json' if outcome=='Success' else 'BASELINE_SOURCE_SHA256.json')
    digest=hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if digest!=receipt.get('source_manifest_sha256'):raise ValueError('Installed source manifest identity mismatch')
    # Same exact manifest checked by cutover finalization; read actual installed files too.
    from m01_install_transaction import safe_path
    for name,expected in manifest.items():
        if sha(regular(safe_path(target,name)))!=expected:raise ValueError('Installed source changed: '+name)
    if outcome=='Success':
        apk=Path(receipt.get('apk') or '')
        if not apk.is_absolute() or sha(regular(apk))!=receipt.get('apk_sha256'):raise ValueError('Delivered APK missing or changed')
    elif receipt.get('apk') or receipt.get('apk_sha256'):raise ValueError('Rollback cannot deliver a candidate APK')
    return {'outcome':outcome,'phase':phase,'receipt_sha256':sha(receipt_path),'local_installation_authorized':outcome=='Success','production_authorized':False,'physical_device_verified':False}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('package','run','target','sha256'):p.add_argument('--'+k,required=True)
    a=p.parse_args()
    try:print(json.dumps(verify(a.package,a.run,a.target,a.sha256)))
    except (ValueError,OSError,KeyError,TypeError,RuntimeError) as e:print(json.dumps({'verified':False,'reason':str(e),'production_authorized':False}));raise SystemExit(2)
