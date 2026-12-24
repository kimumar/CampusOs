"""Durable post-commit lifecycle journal and conservative recovery assessment.
No independently authorized live mutation CLI. A restart intent is persisted *before* allowing the server
or workers to start; after that point even an identical DB hash is insufficient
proof that there were no external side effects. Never restore a post-start DB.
"""
import argparse
import json
import os
import tempfile
from pathlib import Path
from m01_install_transaction import OfflineTransaction, sha, verify_exact, safe_path, atomic_bytes
from verify_target05612 import read_manifest

TRANSITIONS = {
    'committed': 'candidate_restart_intent',
    'candidate_restart_intent': 'candidate_healthy',
    'candidate_healthy': 'candidate_worker_resume_intent',
    'rolled_back': 'baseline_restart_intent',
    'baseline_restart_intent': 'baseline_healthy',
    'baseline_healthy': 'baseline_worker_resume_intent',
}


def advance(tx, phase):
    """Only called by the guarded coordinator. Write before side effects."""
    tx.quiescent()
    state = tx.load()
    if TRANSITIONS.get(state['phase']) != phase:
        raise RuntimeError('Invalid lifecycle journal transition')
    # Source verification is safe even after the server opens the database.
    tx.verify_target(tx.candidate if phase.startswith('candidate_') else tx.base)
    if phase == 'baseline_restart_intent' and any(safe_path(tx.target, n).exists() for n in tx.changed if n not in tx.base):
        raise RuntimeError('Unexpected candidate additions after rollback')
    if phase.endswith('_restart_intent'):
        tx.verify_backups(state)
        key = 'migrated' if phase.startswith('candidate_') else 'original'
        expected = state[key]
        # The live CLI already owns a no-share handle. Use that exact handle;
        # opening a second handle would cause WinError 32 and the former branch
        # skipped logical identity verification altogether.
        if tx.locked_db is not None:
            from sqlite_logical_identity_r18 import require_pre_restart_match
            locked=tx.locked_db
            tx.quiescent()
            observed=locked.digest()
            if observed!=expected:
                with tempfile.TemporaryDirectory(prefix='cw-pre-restart-',dir=tx.backup.parent) as tmp:
                    copy=Path(tmp)/'observed.sqlite3';locked.copy_to(copy)
                    if sha(copy)!=observed:raise RuntimeError('Exclusive snapshot fingerprint mismatch')
                    require_pre_restart_match(copy,tx.backup/(key+'.sqlite3'))
                state['pre_restart_logical_match']={'expected_sha256':expected,'observed_sha256':observed,'key':key}
            if locked.digest()!=observed:raise RuntimeError('Database changed before restart intent')
            tx.quiescent();state['phase']=phase;tx.save(state)
            return phase
        if getattr(tx.guard,'native_live',False):
            raise RuntimeError('Exclusive Windows database handle required before restart intent')
        tx.db_check()
        if tx.db_hash() != expected:
            raise RuntimeError('Database drift before restart intent')
    state['phase'] = phase
    tx.save(state)
    return phase


def assess(tx):
    """Read-only assessment under a freshly verified guard/exclusive handle.
    Does not authorize action, clear locks, stop services, or restore records.
    """
    tx.quiescent()
    state = tx.load()
    phase = state['phase']
    tx.verify_backups(state)
    if phase in set(TRANSITIONS.values()) | {'candidate_completed','baseline_completed'}:
        return {'phase': phase, 'disposition': 'forward_recovery_only', 'automatic_rollback': False}
    if phase not in ('prepared', 'applying', 'rolling_back', 'committed', 'rolled_back'):
        raise RuntimeError('Unknown transaction phase')
    # Refuse corrupt or partially replaced databases: never guess what was written.
    tx.db_check()
    current = tx.db_hash()
    if current not in (state['original'], state['migrated']):
        return {'phase': phase, 'disposition': 'database_drift_manual_review', 'automatic_rollback': False}
    for n in tx.base.keys() | tx.candidate.keys():
        p = safe_path(tx.target, n)
        allowed = {tx.base.get(n), tx.candidate.get(n)} if phase in ('applying', 'rolling_back') else { (tx.candidate if phase == 'committed' else tx.base).get(n) }
        observed = sha(p) if p.is_file() else None if not p.exists() else 'invalid'
        if observed not in allowed:
            return {'phase': phase, 'disposition': 'source_drift_manual_review', 'automatic_rollback': False}
    if getattr(tx.guard,'strict_inventory',False):
        from verify_target05612 import unexpected_inventory
        if unexpected_inventory(tx.target,tx.base|tx.candidate,(tx.db_relative,)):
            return {'phase':phase,'disposition':'unexpected_inventory_manual_review','automatic_rollback':False}
    if phase in ('prepared', 'rolled_back') and current != state['original'] or phase == 'committed' and current != state['migrated']:
        return {'phase': phase, 'disposition': 'database_phase_mismatch', 'automatic_rollback': False}
    return {'phase': phase, 'disposition': {'prepared':'unchanged_baseline', 'applying':'guarded_rollback_review', 'rolling_back':'guarded_rollback_review', 'committed':'verified_commit_before_restart', 'rolled_back':'verified_baseline_before_restart'}[phase], 'automatic_rollback': False}


def recover_before_restart(tx):
    """Only exact, pre-start interrupted apply/rollback can be mutated. Never restart here."""
    result=assess(tx)
    if result['disposition']!='guarded_rollback_review':
        raise RuntimeError('Not a verified pre-restart interrupted transaction')
    tx.rollback()
    return assess(tx)


def create_receipt_once(path,data):
    """Durable exclusive publication, never replace an existing receipt."""
    import os,tempfile
    path=Path(path)
    fd,name=tempfile.mkstemp(prefix='.receipt-',dir=path.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,'wb') as stream:
            stream.write(data);stream.flush();os.fsync(stream.fileno())
        os.link(tmp,path) # Atomic create-new name on the same volume; fail if occupied.
    finally:
        tmp.unlink()


def finalize_receipt(tx, worker_state, archived_lock, evidence, receipt_path, *, archive_sha, apk=None, apk_sha=None):
    """Finalize after verified worker restoration; no database hash or writes after restart.
    The coordinator must provide the saved original maintenance bytes, and evidence from
    its scoped worker guard. No automatic recovery of a missing/partial resume record.
    """
    import re
    from datetime import datetime, timezone
    state=tx.load(); phase=state['phase']; outcome={'candidate_worker_resume_intent':'Success','baseline_worker_resume_intent':'RollbackVerified','candidate_completed':'Success','baseline_completed':'RollbackVerified'}.get(phase)
    if not outcome:raise RuntimeError('Not ready for completion receipt')
    if state.get('guard_fingerprints')!={'worker_state':sha(worker_state),'maintenance_lock':sha(archived_lock)}:raise RuntimeError('Original guard evidence mismatch')
    saved=json.loads(Path(worker_state).read_text(encoding='utf-8-sig')); restored=json.loads(Path(evidence).read_text(encoding='utf-8-sig'))

    # Compare the actual directory identity, not its display spelling. Windows
    # can represent the same directory with different drive/path casing,
    # trailing separators, or resolved path forms. Both paths must still be
    # absolute, existing directories and must resolve to the same filesystem
    # object; a different directory or a missing path remains a hard failure.
    def same_existing_directory(observed, expected):
        import os
        if not isinstance(observed, str) or not observed:
            return False
        try:
            observed_path=Path(observed)
            expected_path=Path(expected)
            if not observed_path.is_absolute() or not expected_path.is_absolute():
                return False
            observed_resolved=observed_path.resolve(strict=True)
            expected_resolved=expected_path.resolve(strict=True)
            if not observed_resolved.is_dir() or not expected_resolved.is_dir():
                return False
            return os.path.samefile(observed_resolved, expected_resolved)
        except (OSError, RuntimeError, TypeError, ValueError):
            return False

    if saved.get('product')!='Campus Walk' or not same_existing_directory(saved.get('project_root'),tx.target):
        raise RuntimeError('Saved worker project identity mismatch')
    if restored.get('product')!='Campus Walk':
        raise RuntimeError('Worker restoration product identity mismatch')
    observed_root=restored.get('project_root')
    if not same_existing_directory(observed_root, tx.target):
        raise RuntimeError(f'Worker restoration project-root identity mismatch: evidence={observed_root!r}; transaction={str(tx.target)!r}')
    if restored.get('outcome')!=outcome:
        raise RuntimeError('Worker restoration outcome mismatch')
    if restored.get('worker_state_sha256')!=sha(worker_state):
        raise RuntimeError('Worker restoration state fingerprint mismatch')
    def identities(rows):
        if not isinstance(rows,list) or len(rows)!=3 or {r['Key'] for r in rows}!={'daily','weekly','autopilot'}:raise RuntimeError('Incomplete worker evidence')
        return sorted((r['Key'],r['Name'],r['Script'],r['TaskPath'],r['Present'],r['WasEnabled']) for r in rows)
    if identities(saved['tasks'])!=identities(restored['tasks']):raise RuntimeError('Restored worker inventory mismatch')
    tx.verify_target(tx.candidate if outcome=='Success' else tx.base)
    if not re.fullmatch(r'[0-9a-f]{64}',archive_sha):raise RuntimeError('Invalid archive fingerprint')
    if outcome=='Success' and (not apk or not apk_sha or sha(apk)!=apk_sha):raise RuntimeError('APK delivery not verified')
    if outcome!='Success' and (apk or apk_sha):raise RuntimeError('Rollback cannot deliver candidate APK')
    receipt={'schema':1,'release':'056.12A','outcome':outcome,'target':str(tx.target),'archive_sha256':archive_sha,'worker_resume_sha256':sha(evidence),'worker_state_sha256':sha(worker_state),'maintenance_sha256':sha(archived_lock),'apk':str(apk) if apk else None,'apk_sha256':apk_sha,'source_manifest_sha256':__import__('hashlib').sha256(json.dumps(tx.candidate if outcome=='Success' else tx.base,sort_keys=True,separators=(',',':')).encode()).hexdigest(),'completed_at':datetime.now(timezone.utc).isoformat(),'local_installation_authorized':outcome=='Success','production_authorized':False,'physical_device_verified':False}
    receipt_path=Path(receipt_path)
    if phase.endswith('_completed') and (not receipt_path.is_file() or sha(receipt_path)!=state.get('completion_receipt_sha256')):
        raise RuntimeError('Completed receipt missing or changed; no reconstruction from unverified evidence')
    if receipt_path.exists():
        existing=json.loads(receipt_path.read_text(encoding='utf-8'))
        if not isinstance(existing,dict) or {k:v for k,v in existing.items() if k!='completed_at'}!={k:v for k,v in receipt.items() if k!='completed_at'}:raise RuntimeError('Existing completion receipt does not match transaction evidence')
        receipt=existing
    else:create_receipt_once(receipt_path,json.dumps(receipt,sort_keys=True,indent=2).encode())
    if phase.endswith('_completed'):return receipt
    state['phase']='candidate_completed' if outcome=='Success' else 'baseline_completed';state['completion_receipt_sha256']=sha(receipt_path);tx.save(state)
    return receipt


def main():
    # Journal transition CLI for the existing release-gated coordinator only.
    from cutover_m08 import LIVE_RELEASE_AUTHORIZED, live_guard
    import os
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('target','state','maintenance','backup'):
        p.add_argument('--'+name, required=True, type=Path)
    action=p.add_mutually_exclusive_group(required=True)
    action.add_argument('--phase', choices=sorted(TRANSITIONS.values()))
    action.add_argument('--inspect', action='store_true', help='Read-only journal assessment; never repairs or restarts')
    action.add_argument('--recover-before-restart', action='store_true')
    action.add_argument('--finalize', action='store_true')
    p.add_argument('--resume-evidence',type=Path);p.add_argument('--receipt',type=Path);p.add_argument('--archive-sha');p.add_argument('--apk',type=Path);p.add_argument('--apk-sha')
    a = p.parse_args()
    if os.name != 'nt':
        raise RuntimeError('Live release not authorized')
    package = Path(__file__).resolve().parents[1]
    from check_m01_package import check
    check(package)
    if not a.inspect:
        from local_install_authority_m08 import require_permit
        run=a.backup.resolve().parent
        authority=require_permit(package,a.target,run)
        expected_lock=run/'original-maintenance.json' if a.finalize else Path(os.environ['LOCALAPPDATA'])/'CampusWalk-LiveRuntime/maintenance.lock'
        if a.backup.resolve()!=run/'backup' or a.state.resolve()!=run/'workers.json' or a.maintenance.resolve()!=expected_lock.resolve():raise RuntimeError('Unexpected recovery evidence paths')
        if a.finalize and (not a.receipt or a.receipt.resolve()!=run/'installation-completion.json' or not a.resume_evidence or a.resume_evidence.resolve()!=run/'worker-resume.json'):raise RuntimeError('Unexpected completion evidence paths')
        if a.finalize and a.archive_sha!=authority['archive_sha256']:raise RuntimeError('Recovery archive mismatch')
    if a.finalize:
        # Original maintenance lock has been archived by the coordinator, not recreated.
        active=Path(os.environ['LOCALAPPDATA'])/'CampusWalk-LiveRuntime/maintenance.lock'
        if active.exists():raise RuntimeError('Active maintenance lock still exists')
        def guard():return False
        guard.fingerprints={'worker_state':sha(a.state),'maintenance_lock':sha(a.maintenance)}
        guard.strict_inventory=True
    else:guard = live_guard(a.target.resolve(), a.state.resolve(), a.maintenance.resolve())
    tx = OfflineTransaction(a.target, package, a.backup, 'backend/local_dev.sqlite3', read_manifest(package/'BASELINE_SOURCE_SHA256.json'), read_manifest(package/'CANDIDATE_SOURCE_SHA256.json'), guard)
    if a.finalize:
        if not all((a.resume_evidence,a.receipt,a.archive_sha)):p.error("Completion evidence required")
        print(json.dumps(finalize_receipt(tx,a.state,a.maintenance,a.resume_evidence,a.receipt,archive_sha=a.archive_sha,apk=a.apk,apk_sha=a.apk_sha)));return
    if a.recover_before_restart:
        from exclusive_sqlite_m08 import windows_exclusive_database
        with windows_exclusive_database(tx.db) as locked:
            tx.locked_db=locked;print(json.dumps(recover_before_restart(tx)))
        return
    if a.inspect:
        if tx.load()['phase'] in set(TRANSITIONS.values()):
            print(json.dumps(assess(tx)));return
        from exclusive_sqlite_m08 import windows_exclusive_database
        with windows_exclusive_database(tx.db) as locked:
            tx.locked_db=locked
            print(json.dumps(assess(tx)))
        return
    if a.phase.endswith('_restart_intent'):
        from exclusive_sqlite_m08 import windows_exclusive_database
        with windows_exclusive_database(tx.db) as locked:
            tx.locked_db = locked
            result = advance(tx,a.phase)
    else:
        result = advance(tx,a.phase)
    print(json.dumps({'phase':result}))


if __name__ == '__main__':
    main()
