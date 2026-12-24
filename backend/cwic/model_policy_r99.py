"""Local-only runtime acceptance contract. Missing/invalid evidence disables inference.
An operator-supplied document is not itself a measurement or release certification.
The runtime checks the digest of the actual locally installed model before each call.
"""
import json
import os
import re
from pathlib import Path
from datetime import datetime, timezone
import http.client
from .academic_generation_r90 import model_enabled, LocalModelConnection
from .local_model_identity_r127 import read_json, digest
from .model_identity_r180 import MODEL, LICENSE, PUBLISHED_MANIFEST_PREFIX, validate_runtime_version
from .bounded_read_r97 import bounded_model_body

REQUIRED_CHECKS = ('license_reviewed', 'quality_reviewed', 'privacy_reviewed',
                   'security_reviewed', 'loopback_only_verified', 'egress_blocked',
                   'resource_measured', 'cost_accepted')
DIGEST = re.compile(r'(?:sha256:)?([a-f0-9]{64})\Z')
MAX_EVIDENCE = 16384


def canonical_digest(value):
    match = DIGEST.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise ValueError('Model digest required')
    return match.group(1)


def validate_evidence(data, model, now):
    fields = {'version','model','digest','license','evidence_sha256','reviewed_at','expires_at','checks','limits','runtime_version'}
    if not isinstance(data,dict) or set(data)!=fields or data['version']!=1 or model!=MODEL or data['model']!=MODEL or not model_enabled(model):
        raise ValueError('Only the selected Qwen3.5-4B model may be accepted')
    if data['license']!=LICENSE:
        raise ValueError('Selected model license mismatch')
    validate_runtime_version(data['runtime_version'])
    digest=canonical_digest(data['digest']);canonical_digest(data['evidence_sha256'])
    if not digest.startswith(PUBLISHED_MANIFEST_PREFIX):raise ValueError('Selected Qwen3.5-4B manifest digest required')
    def instant(raw):
        if not isinstance(raw,str) or len(raw)>40:raise ValueError('Invalid acceptance clock')
        parsed=datetime.fromisoformat(raw.replace('Z','+00:00'))
        if parsed.utcoffset() is None:raise ValueError('Acceptance timezone required')
        return parsed
    reviewed,expiry=instant(data['reviewed_at']),instant(data['expires_at'])
    if not reviewed<=now<expiry or (expiry-reviewed).total_seconds()>31*86400:
        raise ValueError('Model acceptance expired or invalid')
    checks=data['checks'];limits=data['limits']
    if not isinstance(checks,dict) or set(checks)!=set(REQUIRED_CHECKS) or any(v is not True for v in checks.values()):
        raise ValueError('Model acceptance incomplete')
    if not isinstance(limits,dict) or set(limits)!={'per_minute','per_day'} or any(type(v) is not int for v in limits.values()) or not 1<=limits['per_minute']<=3 or not limits['per_minute']<=limits['per_day']<=30:
        raise ValueError('Invalid model fair-use policy')
    return {'model':MODEL,'digest':digest,'license':LICENSE,'runtime_version':data['runtime_version'],'evidence_sha256':data['evidence_sha256'],'expires_at':data['expires_at'],'reviewed_at':data['reviewed_at'],**limits}


def activation_directory(value):
    """An explicit private host directory, never a client-supplied path."""
    path = Path(value)
    if not path.is_absolute() or not path.is_dir() or any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('Protected activation directory required')
    if os.name == 'posix' and path.stat().st_mode & 0o022:
        raise ValueError('Activation directory must not be group/world writable')
    return path


def replacement_policy(now=None):
    """Read existing root-controlled release evidence; never activate or publish it.

    Model evidence is bound to the same production commit and exact owner-reviewed
    artifacts. No legacy environment receipt or client argument is accepted.
    The host must establish the actual artifact, isolation and resource evidence.
    """
    if os.environ.get('CW_ACADEMIC_LOCAL_AI_R90') != 'auto':
        return None
    from . import release_gate056 as release
    from .model_identity_r180 import MODEL as replacement, PUBLISHED_MANIFEST_PREFIX
    from .replacement_acceptance_r187 import review
    from hashlib import sha256
    now = now or datetime.now(timezone.utc)
    commit = os.environ.get('CW_RELEASE_CANDIDATE_SHA','')
    try:
        if not release.SHA.fullmatch(commit) or release.production_blockers(commit, now):
            return None
        root = release.APPROVAL_DIR
        release.trusted_directory(root)
        def decode(raw):
            def unique(pairs):
                out={}
                for k,v in pairs:
                    if k in out:raise ValueError('Duplicate model evidence field')
                    out[k]=v
                return out
            return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid model evidence number')))
        raw = release.trusted_read(root/'model-activation.json', 16384)
        record = decode(raw)
        if (type(record) is not dict or set(record) != {'schema','commit','model','owner_authorized','identity_sha256','benchmark_sha256','review_sha256'}
                or type(record['schema']) is not int or record['schema'] != 1 or record['commit'] != commit
                or record['model'] != replacement or record['owner_authorized'] is not True):
            return None
        def read(name, limit, field):
            data = release.trusted_read(root/name, limit)
            if sha256(data).hexdigest() != digest(record[field]):
                raise ValueError('Replacement evidence identity changed')
            return decode(data)
        identity = read('model-identity.json',65536,'identity_sha256')
        report = read('model-benchmark.json',524288,'benchmark_sha256')
        owner = read('model-review.json',65536,'review_sha256')
        if not digest(identity['manifest_sha256']).startswith(PUBLISHED_MANIFEST_PREFIX):
            return None
        candidate = review(report, identity, owner, report_sha=record['benchmark_sha256'], now=now)
        # Bind downstream compute acceptance to the actual reviewed owner record.
        candidate['evidence_sha256'] = digest(record['review_sha256'])
        candidate['digest'] = digest(candidate['digest'])
        candidate['release_commit'] = commit
        return candidate
    except (ValueError, TypeError, KeyError, AttributeError, OSError, OverflowError, RuntimeError):
        return None


def configured_policy(now=None):
    candidate = replacement_policy(now)
    if candidate is None:
        return None
    try:
        from accounts.ai_transition_r177 import current
        revision,config = current()
        if config['generation_enabled'] is not True or config['thinking'] is not False or candidate['peak_ram_bytes']>config['memory_mib']*1024*1024:
            return None
        return {**candidate,'owner_policy_revision':revision,
                'visual_drawings_enabled':config['visual_drawings'],
                'image_understanding_enabled':config['image_understanding'],
                'context_tokens':config['context_tokens'],
                'normal_tokens':config['normal_tokens'],
                'extended_tokens':config['extended_tokens']}
    except (ValueError, TypeError, KeyError, OSError, RuntimeError, ImportError):
        return None


def verify_installed(policy, *, connection=LocalModelConnection):
    conn=connection('127.0.0.1',11434,timeout=3)
    try:
        conn.request('GET','/api/tags')
        response=conn.getresponse()
        if response.status!=200:raise ValueError('Local model inventory unavailable')
        raw=bounded_model_body(response,65536,deadline_seconds=8)
        inventory=json.loads(raw)
        rows=inventory.get('models') if isinstance(inventory,dict) else None
        if not isinstance(rows,list) or len(rows)!=1 or not isinstance(policy,dict) or policy.get('model')!=MODEL:
            raise ValueError('Exclusive Qwen3.5-4B model inventory required')
        expected=canonical_digest(policy.get('digest'))
        if not expected.startswith(PUBLISHED_MANIFEST_PREFIX):raise ValueError('Selected Qwen3.5-4B manifest digest required')
        matches=[r for r in rows if isinstance(r,dict) and r.get('name')==MODEL]
        if len(matches)!=1 or canonical_digest(matches[0].get('digest'))!=expected:
            raise ValueError('Installed Qwen3.5-4B model digest mismatch')
        runtime_version=validate_runtime_version(policy.get('runtime_version'))
        conn.close()
        conn=connection('127.0.0.1',11434,timeout=3)
        conn.request('GET','/api/version');response=conn.getresponse()
        if response.status!=200:raise ValueError('Runtime version unavailable')
        version=json.loads(bounded_model_body(response,4096,deadline_seconds=8))
        if not isinstance(version,dict) or validate_runtime_version(version.get('version'))!=runtime_version:raise ValueError('Runtime version changed')
    finally:conn.close()


def accepted_policy(data, model, now, *, files=None):
    """Reject the retired legacy import/activation receipt path unconditionally."""
    raise ValueError('Legacy model acceptance is retired; use the Qwen3.5-4B root-controlled replacement policy')
