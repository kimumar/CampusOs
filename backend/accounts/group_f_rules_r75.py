"""Pure Group F acceptance envelope validation. Never creates approval evidence."""
import re
from datetime import datetime, timezone

CHECKS = ('legal_privacy_review','privacy_deletion_export','django_api_concurrency','migration_snapshot_rollback','flutter_device_visual','commercial_load_performance','security_review','historical_settlement','provider_settlement_and_exceptions','activation_negative_tests','google_play_release_policy')
SECURITY = ('CWIC_CANDIDATE_ENABLED','CW_OWNER_MFA_REQUIRED','CW_TRUST_REQUIRED','CW_REQUEST_PROOF_REQUIRED','CW_M15_COMMERCIAL_POSTING_ENABLED')
GROUPS = ('group_a_source_complete','group_b_source_complete','group_c_source_complete','group_d_source_complete','group_e_source_complete','group_f_source_complete')

def digest(value):
    return isinstance(value,str) and re.fullmatch(r'[0-9a-f]{64}',value) is not None

def envelope(receipt, candidate, *, now=None):
    if not isinstance(receipt,dict) or type(receipt.get('schema')) is not int or receipt['schema']!=1 or not digest(candidate) or receipt.get('candidate_manifest_sha256')!=candidate:
        raise ValueError('Exact candidate acceptance required')
    if receipt.get('scope')!='commercial_production' or receipt.get('source_complete') is not True or not isinstance(receipt.get('reviewer'),str) or not receipt['reviewer'].strip():
        raise ValueError('Independent commercial release review required')
    if not isinstance(receipt.get('reviewed_at'),str):raise ValueError('Review timestamp required')
    stamp=datetime.fromisoformat(receipt['reviewed_at'])
    if stamp.tzinfo is None or stamp>(now or datetime.now(timezone.utc)):
        raise ValueError('Invalid acceptance review time')
    rows=receipt.get('checks')
    if not isinstance(rows,dict) or set(rows)!=set(CHECKS):raise ValueError('Incomplete Group F evidence')
    seen=set()
    for check,row in rows.items():
        if not isinstance(row,dict) or row.get('passed') is not True or not digest(row.get('sha256')) or row.get('artifact')!=check+'.json' or row['sha256'] in seen:raise ValueError('Missing or duplicate evidence: '+check)
        seen.add(row['sha256'])
    return True

def legal_ready(required, accepted):
    return set(required)=={'terms','privacy'} and all(type(v) is int and v>0 and v in accepted for v in required.values())
