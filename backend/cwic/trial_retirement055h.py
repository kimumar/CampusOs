"""Maintenance-only key retirement. Retain all ledger rows; fail closed on orphans."""
import os,hashlib,secrets
from django.contrib.auth import get_user_model
from django.db import transaction
from .models import TrialIdentity,TrialKeyContinuity,TrialRetirementProof,ExternalIdentity,DomainEvent
from .trial_rules055e import trial_keys,identity_digest
from .trust_finish_rules055h import retirement_plan,allowed_key_set

def key_fingerprint(key):return hashlib.sha256(b'CampusWalk/trial-key-id/v1\0'+key).hexdigest()

@transaction.atomic
def audit_retirement(fingerprint,*,apply=False,limit=100000):
    keys=trial_keys(os.environ);configured=[key_fingerprint(k) for k in keys]
    if fingerprint not in configured[1:]:raise ValueError('Choose a configured previous key, never the active key')
    continuity=TrialKeyContinuity.objects.select_for_update().get(name='trial')
    allowed_key_set(continuity.fingerprints,continuity.retired_fingerprints,configured)
    if fingerprint not in continuity.fingerprints:raise ValueError('Run the continuity backfill first')
    if type(limit) is not int or not 1<=limit<=1000000:raise ValueError('Invalid maintenance bound')
    records=list(TrialIdentity.objects.order_by('pk').values_list('digest','first_account')[:limit+1])
    if len(records)>limit:raise ValueError('Ledger exceeds maintenance bound; use a separately reviewed migration')
    stored=dict(records)
    def groups():
        users=get_user_model().objects.filter(email_verified=True).values_list('email',flat=True).iterator(chunk_size=500)
        for email in users:yield [identity_digest(key,'email',email) for key in keys]
        for provider,subject in ExternalIdentity.objects.values_list('provider','subject').iterator(chunk_size=500):
            yield [identity_digest(key,provider,subject) for key in keys]
    prior=dict(TrialRetirementProof.objects.values_list('digest','successor'))
    uncovered,links=retirement_plan(stored,groups(),prior,configured.index(fingerprint))
    if apply:
        if uncovered:raise ValueError('Historical identity coverage cannot be proven; retain the previous key')
        # Store only proof links for this retired key, never raw identifiers.
        for old,new in links.items():
            proof,created=TrialRetirementProof.objects.get_or_create(digest=old,defaults={'successor':new})
            if not created and proof.successor!=new:raise ValueError('Existing retirement proof conflict; review manually')
        continuity.fingerprints=sorted(set(configured)-{fingerprint})
        continuity.retired_fingerprints=sorted(set(continuity.retired_fingerprints)|{fingerprint})
        continuity.save(update_fields=['fingerprints','retired_fingerprints'])
        DomainEvent.objects.create(key='trust:keyretire:'+secrets.token_hex(16),kind='trust.trial_key_retired',payload={'fingerprint':fingerprint,'ledger_rows':len(records)})
    return {'ledger_rows':len(records),'uncovered':uncovered,'eligible':uncovered==0,'applied':apply}
