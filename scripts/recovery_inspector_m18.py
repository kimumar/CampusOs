"""Read-only M18 recovery evidence inspector. Never restarts, rolls back or clears maintenance."""
import argparse
import json
import os
import re
import stat
from pathlib import Path
from m01_install_transaction import sha

KNOWN_PHASES = {
    'prepared', 'applying', 'rolling_back', 'committed', 'rolled_back',
    'candidate_restart_intent', 'candidate_healthy', 'candidate_worker_resume_intent',
    'baseline_restart_intent', 'baseline_healthy', 'baseline_worker_resume_intent',
    'candidate_completed', 'baseline_completed',
}
FORWARD_ONLY = {
    'candidate_restart_intent', 'candidate_healthy', 'candidate_worker_resume_intent',
    'baseline_restart_intent', 'baseline_healthy', 'baseline_worker_resume_intent',
    'candidate_completed', 'baseline_completed',
}


def regular(path):
    path = Path(path)
    st = path.lstat()
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode) or getattr(st, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400):
        raise ValueError('Recovery evidence contains an unsafe file')
    return path


def inspect(run, archive, expected_sha256, target):
    run = Path(run).resolve(); archive = regular(archive); target = Path(target).resolve()
    if not re.fullmatch(r'[a-fA-F0-9]{64}', expected_sha256 or '') or sha(archive).lower() != expected_sha256.lower():
        raise ValueError('Recovery archive fingerprint mismatch')
    if os.name == 'nt':
        local = Path(os.environ.get('LOCALAPPDATA', '')).resolve()
        if run.parent != local or not re.fullmatch(r'CampusWalk-M08-Cutover-[a-f0-9]{32}', run.name):
            raise ValueError('Unexpected private recovery directory')
    validation = json.loads(regular(run / 'validation.json').read_text(encoding='utf-8-sig'))
    if validation.get('archive_sha256', '').lower() != expected_sha256.lower() or Path(validation.get('target', '')).resolve() != target:
        raise ValueError('Validation receipt does not match recovery archive and target')
    apk = regular(validation['apk'])
    if sha(apk) != validation.get('apk_sha256'):
        raise ValueError('Retained APK fingerprint mismatch')
    journal_path = regular(run / 'backup' / 'transaction.json')
    journal = json.loads(journal_path.read_text(encoding='utf-8-sig'))
    phase = journal.get('phase')
    if phase not in KNOWN_PHASES or Path(journal.get('target', '')).resolve() != target:
        raise ValueError('Unknown or mismatched transaction journal')
    state = regular(run / 'workers.json')
    lock = regular(run / 'original-maintenance.json')
    fingerprints = journal.get('guard_fingerprints')
    if not isinstance(fingerprints, dict) or fingerprints.get('worker_state') != sha(state) or fingerprints.get('maintenance_lock') != sha(lock):
        raise ValueError('Original worker or maintenance evidence fingerprint mismatch')
    if phase in FORWARD_ONLY:
        disposition = 'forward_recovery_only'
    elif phase == 'prepared':
        disposition = 'unchanged_or_precommit_review'
    elif phase in ('applying', 'rolling_back'):
        disposition = 'guarded_pre_restart_recovery_review'
    elif phase in ('committed', 'rolled_back'):
        disposition = 'verified_commit_or_rollback_before_restart'
    else:
        disposition = 'manual_review'
    return {'phase': phase, 'disposition': disposition, 'archive_sha256': expected_sha256.lower(),
            'target': str(target), 'journal_sha256': sha(journal_path),
            'worker_state_sha256': sha(state), 'maintenance_sha256': sha(lock),
            'automatic_rollback': False, 'automatic_restart': False,
            'maintenance_lock_must_be_preserved_on_ambiguity': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True, type=Path)
    parser.add_argument('--archive', required=True, type=Path)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--target', required=True, type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(inspect(args.run, args.archive, args.sha256, args.target), indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({'ready': False, 'reason': str(exc), 'automatic_rollback': False, 'automatic_restart': False}, indent=2))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
