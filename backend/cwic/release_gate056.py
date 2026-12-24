"""Host-side release gate. No network, Django, database or deployment side effects.
Evidence is a human-reviewed attestation, not independent proof of test correctness.
"""
import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import stat

APPROVAL_DIR = Path('/etc/campuswalk/release056')
GATES = ('baseline', 'django_sqlite', 'django_postgres', 'flutter', 'android_device',
         'career_live', 'finance', 'restore', 'performance', 'upgrade_rollback',
         'architecture', 'staging', 'security')
SHA = re.compile(r'[0-9a-f]{40}\Z')
DIGEST = re.compile(r'[0-9a-f]{64}\Z')


def timestamp(value):
    if not isinstance(value, str) or not value.endswith('Z'):
        raise ValueError('UTC timestamp required')
    return datetime.fromisoformat(value[:-1]+'+00:00')


def inspect_evidence(commit, record, evidence_reader, now):
    """Pure assessment; caller must establish trust of record and evidence storage."""
    blockers = []
    if not isinstance(commit, str) or not SHA.fullmatch(commit):
        return ['Invalid commit identity']
    if not isinstance(record, dict):
        return ['Missing or invalid approval record']
    if type(record.get('schema')) is not int or record.get('schema') != 1 or record.get('commit') != commit:
        blockers.append('Approval schema or commit mismatch')
    if record.get('mode') != 'production' or record.get('owner_authorized') is not True:
        blockers.append('Explicit production authorization missing')
    try:
        issued = timestamp(record.get('authorized_at'))
        expires = timestamp(record.get('expires_at'))
        if not issued <= now < expires <= issued + timedelta(days=7):
            raise ValueError('authorization time')
    except (ValueError, TypeError, OverflowError):
        issued = now
        blockers.append('Authorization invalid or expired')
    gates = record.get('gates')
    if not isinstance(gates, dict):
        gates = {}
    if set(gates) != set(GATES):
        blockers.append('Evidence gate set incomplete or unknown')
    for gate in GATES:
        item = gates.get(gate)
        try:
            if not isinstance(item, dict) or item.get('status') != 'passed' or item.get('commit') != commit:
                raise ValueError('status')
            checked = timestamp(item.get('checked_at'))
            if not issued - timedelta(days=30) <= checked <= issued:
                raise ValueError('freshness')
            digest = item.get('sha256')
            if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
                raise ValueError('digest')
            content = evidence_reader(gate)
            if not content or hashlib.sha256(content).hexdigest() != digest:
                raise ValueError('evidence mismatch')
        except (ValueError, TypeError, OSError, OverflowError):
            blockers.append(f'{gate}: missing, invalid, stale or mismatched evidence')
    return blockers


def supports_host_trust():
    return os.name == 'posix' and all(hasattr(os, flag) for flag in ('O_NOFOLLOW','O_NONBLOCK','geteuid'))


def require_host_trust():
    if not supports_host_trust():
        raise ValueError('Production evidence requires a supported POSIX host')


def trusted_directory(path):
    require_host_trust()
    # Fixed absolute path; no caller-supplied approval path or environment override.
    for directory in (path, *path.parents):
        st = directory.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022:
            raise ValueError('Approval directory not root-controlled')


def trusted_read(path, limit):
    require_host_trust()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        st = os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022 or st.st_size > limit:
            raise ValueError('Evidence file not trusted')
        data = stream.read(limit+1)
        if len(data)>limit:
            raise ValueError('Evidence oversized')
        return data


def production_blockers(commit, now=None):
    now = now or datetime.now(timezone.utc)
    try:
        trusted_directory(APPROVAL_DIR)
        record = json.loads(trusted_read(APPROVAL_DIR/'approval.json', 65536))
        return inspect_evidence(commit, record,
            lambda gate: trusted_read(APPROVAL_DIR/(gate+'.evidence'), 1024*1024), now)
    except (ValueError, TypeError, OSError, OverflowError):
        return ['Root-controlled owner approval/evidence unavailable or invalid']


def observed_status(now=None):
    """Optional read-only observation inside web/worker; never grants deployment."""
    commit=os.environ.get('CW_RELEASE_CANDIDATE_SHA','')
    if not SHA.fullmatch(commit):
        return {'state':'unobserved','commit':None,'blockers':['Candidate commit not configured for observation']}
    blockers=production_blockers(commit,now)
    return {'state':'blocked_or_unavailable' if blockers else 'attested_evidence_passed',
            'commit':commit,'blockers':blockers}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('development','staging','production'))
    parser.add_argument('commit')
    args=parser.parse_args()
    blockers = production_blockers(args.commit) if args.mode=='production' else ([] if SHA.fullmatch(args.commit) else ['Invalid commit identity'])
    result={'mode':args.mode,'commit':args.commit,'blockers':blockers,
            'production_authorized':args.mode=='production' and not blockers,
            'note':'Development/staging are isolated validation only; no production authorization. Evidence attested by owner, not independently verified.'}
    print(json.dumps(result,indent=2))
    return 2 if blockers else 0

if __name__=='__main__':
    raise SystemExit(main())
