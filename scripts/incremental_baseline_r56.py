"""Read-only R55 baseline and source restoration contracts. No installation or provider actions."""
import argparse
import ast
import re
import hashlib
import json
from pathlib import Path
from verify_target05612 import read_manifest, verify, _stable_digest, _no_duplicate_pairs
from m01_install_transaction import same_existing_directory

PIN = 'baseline/R55_INSTALLATION_PIN.json'
PLAN = 'baseline/R56_INCREMENTAL_MIGRATION_PLAN.json'

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=_no_duplicate_pairs)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def canonical(manifest):
    return sha(json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode())

def baseline(package):
    package = Path(package)
    pin = read_json(package/PIN)
    raw = (package/'BASELINE_SOURCE_SHA256.json').read_bytes()
    manifest = read_manifest(package/'BASELINE_SOURCE_SHA256.json')
    if (pin.get('schema') != 1 or pin.get('revision') != 'R55' or pin.get('production_authorized') is not False
            or raw != (package/'baseline/R55_SOURCE_SHA256.json').read_bytes()
            or sha(raw) != pin.get('manifest_sha256') or canonical(manifest) != pin.get('canonical_manifest_sha256')
            or len(manifest) != pin.get('source_entries')):
        raise ValueError('R55 installed baseline identity mismatch')
    report = package/'validation-evidence/R55_OWNER_LIVE_EVIDENCE.json'
    if _stable_digest(report.parent, report.name) != pin.get('historical_live_report_sha256'):
        raise ValueError('R55 historical evidence mismatch')
    evidence = read_json(report)
    if (evidence.get('archive_sha256') != pin['archive_sha256'] or evidence.get('receipt_sha256') != pin['receipt_sha256']
            or evidence.get('local_authorization',{}).get('candidate_manifest_sha256') != pin['manifest_sha256']
            or evidence.get('completion_verification',{}).get('outcome') != 'Success'
            or evidence.get('local_installation_authorized') is not True or evidence.get('production_authorized') is not False):
        raise ValueError('R55 completion report does not establish a local installed baseline')
    return pin, manifest

def migration_plan_path(package):
    package = Path(package)
    if (package/PIN).is_file():
        pin, _ = baseline(package)
        plan = read_json(package/PLAN)
        if (plan.get('schema') != 1 or plan.get('baseline_manifest_sha256') != pin['manifest_sha256']
                or plan.get('expected_new_migrations') != ['accounts.0050_legacy_mobile_session_r57','accounts.0051_academic_quota_m24','accounts.0052_m15_grouped_allocations_r72','accounts.0053_m15_case_allocation_r74','accounts.0054_dashboard_layout_r86','accounts.0055_m15_zero_refund_r86','accounts.0056_m15_nonbank_receipt_r87','accounts.0057_provider_credit_r94','accounts.0058_auth_throttle_r95','accounts.0059_infra_observation_r96','accounts.0060_infra_reservation_r97','accounts.0061_academic_sync_r98','accounts.0062_offline_grant_r99','accounts.0063_task_metadata_r100','accounts.0064_brain_state_r105','accounts.0065_infra_reconcile_r112','accounts.0066_browser_security_epoch_r113','accounts.0067_approved_price_defaults_r132','campus_gigs.0009_legacy_fence_r98','campus_pulse.0002_progress_delta_r96','cwic.0047_mixed_provider_batch_r72','cwic.0048_commercial_event_time_r75','cwic.0049_subscription_nonbank_clearing_r78','cwic.0050_expiry_indexes_r98','cwic.0051_android_restore_r109','cwic.0052_journal_indexes_r114','cwic.0053_resource_admission_r119','cwic.0054_opportunity_owner_block_r137','cwic.0055_career_ai_cache_r139'] or plan.get('approved_mutable_projection') is not None):
            raise ValueError('Exact candidate incremental migration inventory required; database snapshot rollback required for shared allocations')
        return package/PLAN
    old = package/'handoff/R30_MIGRATION_PLAN.json'
    return old if old.is_file() else package/'handoff/R17_COMPLETED_M08_BASELINE.json'


def offline_migration_inventory(package, candidate_manifest):
    """Inventory pinned source only; never import migration modules or Django.

    A static order is not the runtime Django graph. Symbolic dependencies and
    the old approved execution plan remain separate, explicit release blockers.
    """
    package = Path(package)
    _, base = baseline(package)
    if Path(candidate_manifest).name != candidate_manifest:
        raise ValueError('Expected package-local candidate manifest')
    candidate = read_manifest(package/candidate_manifest)
    pattern = re.compile(r'backend/([a-zA-Z_][a-zA-Z0-9_]*)/migrations/([0-9][a-zA-Z0-9_]+)\.py')
    def index(manifest):
        return {m.group(1)+'.'+m.group(2): path for path in manifest if (m:=pattern.fullmatch(path))}
    old, new = index(base), index(candidate)
    if any(new.get(key)!=path or candidate.get(path)!=base[path] for key,path in old.items()):
        raise ValueError('Historical migration source changed or removed')
    actual = {p.relative_to(package).as_posix() for p in (package/'backend').glob('*/migrations/*.py') if pattern.fullmatch(p.relative_to(package).as_posix())}
    if actual!=set(new.values()):raise ValueError('Unmanifested or missing migration source')
    pending = set(new)-set(old)
    rows = {}
    for key in sorted(pending):
        path=new[key]
        data=(package/path).read_bytes()
        if sha(data)!=candidate[path] or _stable_digest(package,path)!=candidate[path]:
            raise ValueError('Migration fingerprint mismatch: '+key)
        tree=ast.parse(data,filename=path)
        classes=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Migration']
        if len(classes)!=1:raise ValueError('Unexpected Migration class: '+key)
        assignments=[n.value for n in classes[0].body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='dependencies' for t in n.targets)]
        if len(assignments)!=1 or not isinstance(assignments[0],(ast.List,ast.Tuple)):
            raise ValueError('Migration dependencies require explicit source review: '+key)
        deps=[]; symbolic=[]
        for expr in assignments[0].elts:
            try: value=ast.literal_eval(expr)
            except (ValueError,TypeError,SyntaxError):
                symbolic.append(ast.unparse(expr));continue
            if not isinstance(value,tuple) or len(value)!=2 or not all(isinstance(x,str) for x in value):
                raise ValueError('Invalid migration dependency: '+key)
            dep='.'.join(value)
            if dep not in new:
                symbolic.append(dep)
            else:deps.append(dep)
        rows[key]={'path':path,'sha256':candidate[path],'local_dependencies':sorted(set(deps)),'unresolved_runtime_dependencies':sorted(set(symbolic))}
    ordered=[]; done=set(old)
    while pending:
        ready=sorted(k for k in pending if set(rows[k]['local_dependencies'])<=done)
        if not ready:raise ValueError('Cycle in static local migration graph')
        ordered.extend(ready);done.update(ready);pending.difference_update(ready)
    approved=set(read_json(migration_plan_path(package))['expected_new_migrations'])
    return {'candidate_manifest':candidate_manifest,'candidate_manifest_sha256':sha((package/candidate_manifest).read_bytes()),
            'baseline_migrations':len(old),'new_migrations':len(rows),'static_local_order':ordered,'migrations':rows,
            'not_in_historical_approved_plan':sorted(set(rows)-approved),'historical_plan_missing_from_candidate':sorted(approved-set(rows)),
            'runtime_graph_verified':False,'migration_execution_authorized':False,'installation_authorized':False,'production_authorized':False}


def active_candidate_manifest(package):
    """Read the revision-specific source manifest, not the historical alias."""
    package=Path(package)
    validation=read_json(package/'VALIDATION_REPORT.json')
    name=validation.get('candidate_manifest_path','CANDIDATE_SOURCE_SHA256.json')
    if Path(name).name!=name:raise ValueError('Unsafe active candidate manifest')
    manifest_path=package/name
    if validation.get('candidate_manifest_sha256') and _stable_digest(package,name)!=validation['candidate_manifest_sha256']:
        raise ValueError('Active candidate manifest fingerprint mismatch')
    return read_manifest(manifest_path)

def restore_baseline(package, destination, prefix=''):
    """Reconstruct exact old source from unchanged candidate and retained replaced files."""
    package, destination = Path(package), Path(destination)
    _, base = baseline(package)
    candidate = active_candidate_manifest(package)
    for name, expected in base.items():
        if not name.startswith(prefix):
            continue
        rel = name if candidate.get(name) == expected else 'baseline/replaced/' + name
        if _stable_digest(package, rel) != expected:
            raise ValueError('R55 source reconstruction mismatch: ' + name)
        out = destination/name
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open('xb') as f:
            f.write((package/rel).read_bytes())
    return base

def verify_installed(package, target, run, reference):
    package, target, run, reference = map(Path, (package,target,run,reference))
    pin, manifest = baseline(package)
    if run.name != 'CampusWalk-M08-Cutover-' + pin['transaction_id']:
        raise ValueError('Wrong R55 transaction directory')
    if _stable_digest(run, 'installation-completion.json') != pin['receipt_sha256']:
        raise ValueError('R55 completion receipt fingerprint mismatch')
    receipt = read_json(run/'installation-completion.json')
    journal = read_json(run/'backup/transaction.json')
    if (receipt.get('schema') != 1 or receipt.get('outcome') != 'Success' or receipt.get('archive_sha256') != pin['archive_sha256']
            or receipt.get('source_manifest_sha256') != pin['canonical_manifest_sha256']
            or receipt.get('local_installation_authorized') is not True or receipt.get('production_authorized') is not False
            or journal.get('phase') != 'candidate_completed' or journal.get('completion_receipt_sha256') != pin['receipt_sha256']
            or journal.get('candidate') != manifest or not same_existing_directory(receipt['target'], target)
            or not same_existing_directory(journal['target'], target)):
        raise ValueError('R55 completion lifecycle identity mismatch')
    for field, name in [('worker_resume_sha256','worker-resume.json'),('worker_state_sha256','workers.json'),('maintenance_sha256','original-maintenance.json')]:
        if _stable_digest(run,name) != receipt.get(field):
            raise ValueError('R55 worker or maintenance evidence mismatch: ' + name)
    if journal.get('guard_fingerprints') != {'worker_state':receipt['worker_state_sha256'],'maintenance_lock':receipt['maintenance_sha256']}:
        raise ValueError('R55 original guard evidence mismatch')
    if _stable_digest(reference.parent,reference.name) != receipt.get('apk_sha256'):
        raise ValueError('R55 reference APK fingerprint mismatch')
    result = verify(target, manifest, strict_inventory=True)
    if not result['expected_paths_match']:
        raise ValueError('R55 installed source drift: ' + json.dumps(result['findings'][:20]))
    return {'r55_baseline_verified':True,'matched_paths':result['matched_paths'],'reference_apk_sha256':receipt['apk_sha256'],'local_installation_authorized_for_new_candidate':False,'production_authorized':False}

if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('package','target','run','reference'):p.add_argument('--'+k,required=True,type=Path)
    a=p.parse_args()
    try:print(json.dumps(verify_installed(a.package,a.target,a.run,a.reference)))
    except (ValueError,OSError,KeyError,TypeError,RuntimeError) as e:print(json.dumps({'verified':False,'reason':str(e),'production_authorized':False}));raise SystemExit(2)
