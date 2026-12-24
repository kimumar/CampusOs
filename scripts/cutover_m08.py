"""Unified frozen-snapshot cutover. Live entry is release-gated; fixtures use coordinate.
A post-restart failure is NOT permission to overwrite a database which may have new writes.
"""
import argparse,json,os,subprocess,sys,tempfile
from pathlib import Path
from contextlib import contextmanager
from m01_install_transaction import OfflineTransaction,sha,verify_exact,atomic_bytes
from exclusive_sqlite_m08 import windows_exclusive_database
from verify_target05612 import read_manifest
from rehearse_m01_migration import snapshot,configure,EXPECTED,approved_price_projection,require_preserved_snapshot

# A packaged candidate starts unauthorized; the Windows coordinator must generate
# a matching owner-local permit after fresh native and DB acceptance.
LIVE_RELEASE_AUTHORIZED=False

def migrate_frozen(copy,work):
    root=Path(__file__).resolve().parents[1]
    from incremental_baseline_r56 import migration_plan_path
    before=snapshot(copy,approved_m09_price=approved_price_projection(root))
    lineage=migration_plan_path(root)
    if lineage.is_file():
        from rehearse_m08_to_r14 import applied_history, migration_records, require_history_transition, require_original_migration_records
        before_history=applied_history(copy);before_records=migration_records(copy)
    configure(copy,work)
    import django
    django.setup()
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor
    from django.core.management import call_command
    if connection.vendor!='sqlite' or Path(connection.settings_dict['NAME']).resolve()!=copy.resolve():raise RuntimeError('Not a frozen SQLite copy')
    executor=MigrationExecutor(connection);executor.loader.check_consistent_history(connection)
    plan=executor.migration_plan(executor.loader.graph.leaf_nodes())
    expected=EXPECTED if not lineage.is_file() else [tuple(v.split('.',1)) for v in json.loads(lineage.read_text())['expected_new_migrations']]
    if any(back for _,back in plan) or sorted((m.app_label,m.name) for m,_ in plan)!=sorted(expected):raise RuntimeError('Unexpected migration plan')
    call_command('migrate',interactive=False,verbosity=0)
    call_command('check',verbosity=0)
    connection.close()
    require_preserved_snapshot(copy,before,context='Migration altered existing application records outside approved projection')
    executor=MigrationExecutor(connection)
    if executor.migration_plan(executor.loader.graph.leaf_nodes()):raise RuntimeError('Migration incomplete')
    connection.close()
    if lineage.is_file():
        require_history_transition(before_history,applied_history(copy),[app+'.'+name for app,name in expected])
        require_original_migration_records(before_records,migration_records(copy))


def coordinate(target,package,backup,db_relative,base,candidate,guard,lock_factory,migrate,accept):
    """Acquire once, copy exact frozen bytes, migrate separately, commit/rollback under same handle."""
    target,package,backup=map(lambda p:Path(p).resolve(),(target,package,backup))
    verify_exact(target,base,strict_inventory=getattr(guard,"strict_inventory",False),runtime_files=(db_relative,));verify_exact(package,candidate)
    if guard() is not True:raise RuntimeError('Maintenance guard missing')
    with lock_factory(target/db_relative) as locked:
        with tempfile.TemporaryDirectory(prefix='cw-frozen-migration-',dir=backup.parent) as scratch:
            work=Path(scratch);frozen=work/'frozen.sqlite3';locked.copy_to(frozen)
            original=locked.digest()
            if sha(frozen)!=original:raise RuntimeError('Frozen snapshot mismatch')
            migrate(frozen,work)
            if guard() is not True or locked.digest()!=original:raise RuntimeError('Maintenance or database drift')
            tx=OfflineTransaction(target,package,backup,db_relative,base,candidate,guard,locked_db=locked)
            tx.prepare(frozen)
            tx.commit(accept)
            return {'phase':tx.load()['phase'],'original_sha256':original,'migrated_sha256':locked.digest()}


def valid_pause_state(s,l,target,state):
    try:
        specs={'daily':('CampusWalk-CampusGigs-Daily','Run-CampusGigs-Daily.ps1'), 'weekly':('CampusWalk-CampusGigs-Weekly','Run-CampusGigs-Weekly.ps1'), 'autopilot':('CampusWalk-CWIC-Autopilot','Run-CampusWalk-Autopilot.ps1')}
        rows=s['tasks']; runtime=s['runtime']
        return (s['version']==1 and s['product']==l['product']=='Campus Walk' and l['reason']=='installation'
                and Path(s['project_root']).resolve()==target and Path(l['state_file']).resolve()==state
                and isinstance(rows,list) and len(rows)==3 and {r['Key'] for r in rows}==set(specs)
                and all(r['Name']==specs[r['Key']][0] and Path(r['Script']).resolve()==target/'scripts'/specs[r['Key']][1]
                        and all(type(r[k]) is bool for k in ('Present','WasEnabled','WasRunning')) for r in rows)
                and type(runtime['Present']) is bool and all(isinstance(runtime[k],str) for k in ('Python','Launcher','Profile'))
                and isinstance(runtime['RunningKinds'],list))
    except (KeyError,TypeError,ValueError,OSError):return False


def live_guard(target,state,lock):
    state_hash=sha(state);lock_hash=sha(lock)
    def guard():
        try:
            s=json.loads(state.read_text(encoding='utf-8-sig'));l=json.loads(lock.read_text(encoding='utf-8-sig'))
            if sha(state)!=state_hash or sha(lock)!=lock_hash or not valid_pause_state(s,l,target,state):return False
            if os.name!='nt':return False
            exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
            result=subprocess.run([str(exe),'-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(Path(__file__).with_name('CampusWalk-WorkerGuard056y.ps1')),'-Action','AssertPaused','-ProjectRoot',str(target),'-StatePath',str(state)],capture_output=True,text=True,timeout=60)
            return result.returncode==0 and 'WORKER_GUARD_QUIESCENT' in result.stdout.splitlines() and sha(state)==state_hash and sha(lock)==lock_hash
        except (OSError,ValueError,KeyError,subprocess.SubprocessError):return False
    guard.fingerprints={'worker_state':state_hash,'maintenance_lock':lock_hash}
    guard.strict_inventory=True
    guard.native_live=True
    return guard

def live(args):
    if os.name!='nt':raise RuntimeError('Windows required')
    package=Path(__file__).resolve().parents[1];target=args.target.resolve();state=args.state.resolve();lock=args.maintenance.resolve()
    from check_m01_package import check
    from legacy_reconciliation_m08 import LegacyReconciliation
    from verify_target05612 import read_validation_policy
    check(package)
    from local_install_authority_m08 import require_permit,read_legacy
    run=args.backup.resolve().parent
    authority=require_permit(package,target,run,fresh=True)
    if args.backup.resolve()!=run/'backup' or state!=run/'workers.json' or lock!=(Path(os.environ['LOCALAPPDATA'])/'CampusWalk-LiveRuntime/maintenance.lock').resolve() or not args.legacy_approval or args.legacy_approval.resolve()!=run/'legacy-approved.json':raise RuntimeError('Unexpected cutover evidence paths')
    if args.legacy_approval_sha256!=authority['legacy_sha256']:raise RuntimeError('Legacy authorization mismatch')
    guard=live_guard(target,state,lock)
    base=read_manifest(package/'BASELINE_SOURCE_SHA256.json');candidate=read_manifest(package/'CANDIDATE_SOURCE_SHA256.json')
    def migrate(copy,work):
        subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--migrate-copy',str(copy),'--work',str(work)],check=True,timeout=900)
    if not args.legacy_approval or not args.legacy_approval_sha256 or sha(args.legacy_approval)!=args.legacy_approval_sha256:
        raise RuntimeError('Explicit hash-bound legacy approval required')
    approved=read_legacy(args.legacy_approval)
    reconciliation=LegacyReconciliation(target,args.backup.resolve().parent/'legacy-vault',base,candidate,
        read_validation_policy(package/'BASELINE_SOURCE_SHA256.json'),approved,guard)
    from local_install_authority_m08 import inventory,write_new
    run=args.backup.resolve().parent
    abort=run/'safe-precommit-abort.json'
    journal=args.backup/'transaction.json'
    if args.verify_safe_abort:
        row=json.loads(abort.read_text())
        if row.get('guard')!=guard.fingerprints or row.get('legacy_sha256')!=authority['legacy_sha256'] or journal.exists() and json.loads(journal.read_text()).get('phase')!='prepared':
            raise RuntimeError('Not an exact verified precommit abort')
        with windows_exclusive_database(target/'backend/local_dev.sqlite3') as locked:
            if not guard() or locked.digest()!=row['original_sha256'] or inventory(package,target)!=approved:
                raise RuntimeError('Precommit abort drift; retain maintenance')
            locked.snapshot()
        return {'verified_precommit_abort':True}
    # Acquire the exclusive handle BEFORE any legacy-file mutations. The same
    # handle stays held through reconciliation, frozen migration and rollback.
    with windows_exclusive_database(target/'backend/local_dev.sqlite3') as locked:
        original=locked.digest();locked.snapshot()
        locked.copy_to(run/'precutover-original.sqlite3')
        if sha(run/'precutover-original.sqlite3')!=original:raise RuntimeError('Precutover backup hash mismatch')
        @contextmanager
        def held(path):
            if Path(path).resolve()!=locked.path:raise RuntimeError('Wrong held DB')
            yield locked
        try:
            reconciliation.prepare();reconciliation.apply();reconciliation.verify_archive()
            result=coordinate(target,package,args.backup,'backend/local_dev.sqlite3',base,candidate,guard,held,migrate,lambda:guard() and reconciliation.verify_archive() and verify_exact(target,candidate,strict_inventory=True,runtime_files=("backend/local_dev.sqlite3",)) is None)
        except BaseException:
            # Only a completely unchanged DB and a pre-apply journal can permit
            # restoring legacy names. For a rolled-back applied transaction,
            # keep its verified legacy archive and let the lifecycle journal
            # coordinate the baseline restart. Never overwrite unknown bytes.
            phase=json.loads(journal.read_text()).get('phase') if journal.exists() else None
            if phase in (None,'prepared') and guard() and locked.digest()==original:
                if reconciliation.journal.is_file():reconciliation.rollback()
                if inventory(package,target)==approved:
                    locked.snapshot()
                    write_new(abort,{'schema':1,'original_sha256':original,'guard':guard.fingerprints,'legacy_sha256':authority['legacy_sha256']})
            raise
    result['legacy_journal_sha256']=sha(reconciliation.journal)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--target',type=Path);p.add_argument('--state',type=Path);p.add_argument('--maintenance',type=Path);p.add_argument('--backup',type=Path);p.add_argument('--migrate-copy',type=Path);p.add_argument('--work',type=Path);p.add_argument('--legacy-approval',type=Path);p.add_argument('--legacy-approval-sha256');p.add_argument('--verify-safe-abort',action='store_true');a=p.parse_args()
    if a.migrate_copy:
        # Private scratch only; cannot be invoked against the installed database.
        if not a.work or a.migrate_copy.resolve()!=a.work.resolve()/'frozen.sqlite3' or not a.work.name.startswith('cw-frozen-migration-'):raise ValueError('Expected private frozen migration scratch')
        migrate_frozen(a.migrate_copy,a.work);return
    if not all((a.target,a.state,a.maintenance,a.backup)):p.error('Required cutover inputs absent')
    print(json.dumps(live(a)))
if __name__=='__main__':main()
