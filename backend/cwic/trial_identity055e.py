"""Only exact verified identity reuse prevents a new trial; shared devices do not.
Existing entitlements are grandfathered. A separate stable secret is required.
"""
import os,secrets
from django.conf import settings
from django.db import transaction
from .models import TrialIdentity,DomainEvent
from .trial_rules055e import identity_digest,trial_keys

def digests(user,provider=None,subject=None):
    values=[]
    for secret in trial_keys(os.environ):
        values.append(identity_digest(secret,'email',user.email))
        if provider:values.append(identity_digest(secret,provider,subject))
    return sorted(set(values))

@transaction.atomic
def claim_trial(user,provider=None,subject=None):
    if not getattr(settings,'CW_TRIAL_IDENTITY_ENABLED',False):return True
    from .trial_continuity055g import check_and_record
    check_and_record(user._state.db or 'default')
    # Savepoint ensures partial claims are reverted when a second identity conflicts.
    try:
        with transaction.atomic():
            for digest in digests(user,provider,subject):
                record,_=TrialIdentity.objects.get_or_create(digest=digest,defaults={'first_account':user.pk})
                if record.first_account!=user.pk:raise ReusedTrial()
    except ReusedTrial:
        DomainEvent.objects.create(key='trust:trial:'+secrets.token_hex(16),kind='trust.trial_identity_reused',payload={'account':str(user.pk)})
        return False
    return True

class ReusedTrial(Exception):pass

@transaction.atomic
def record_existing(user,provider=None,subject=None):
    from .trial_continuity055g import check_and_record
    check_and_record(user._state.db or 'default')
    # Migrate each identity independently. Do not merge a linked email and a
    # provider subject which may have historical records on different accounts.
    identities=[('email',user.email)]
    if provider:identities.append((provider,subject))
    for kind,value in identities:
        values=[identity_digest(key,kind,value) for key in trial_keys(os.environ)]
        prior=list(TrialIdentity.objects.select_for_update().filter(digest__in=values).order_by('created_at','pk'))
        owner=prior[0].first_account if prior else user.pk
        for digest in sorted(values):TrialIdentity.objects.get_or_create(digest=digest,defaults={'first_account':owner})
