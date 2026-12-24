"""Indicators for owner triage only. Never treat signals as fraud or block automatically."""
import uuid
SIGNALS={'trust.trial_identity_reused':2,'trust.device_reuse':1,'trust.device_recovery':2,'trust.account_security_changed':1,'trust.apple_risk_review':4,'trust.provider_unlinked':2,'trust.refresh_replay':5,'trust.owner_mfa_emergency_reset':4,'trust.owner_mfa_seed_rotated':2}

def classify(kind,payload):
    weight=SIGNALS.get(kind)
    if not weight or not isinstance(payload,dict):return None
    try:account=str(uuid.UUID(str(payload.get('account'))))
    except (ValueError,TypeError,AttributeError):return None
    return account,weight

def next_status(current,action):
    return {('open','acknowledge'):'reviewing',('open','resolve'):'resolved',('reviewing','resolve'):'resolved',('resolved','reopen'):'open'}.get((current,action))

def severity(score):
    return 'high' if score>=8 else 'review' if score>=4 else 'informational'
