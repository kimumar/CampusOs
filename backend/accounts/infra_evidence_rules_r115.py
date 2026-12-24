"""Evidence reminders only: never refresh the age of an attestation."""
from datetime import timedelta
from .infra_budget_rules_r96 import MAX_AGE, fresh

WARN_BEFORE=timedelta(hours=6)

def evidence_state(observed, now, *, valid):
    if not valid or observed is None:return 'missing_or_invalid'
    if not fresh(observed,now):return 'expired'
    return 'refresh_due' if now-observed>=MAX_AGE-WARN_BEFORE else 'current'
