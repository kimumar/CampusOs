from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .models import StudentUser,CampusBusinessSettings

@transaction.atomic
def activate_verified(user):
    current=StudentUser.objects.select_for_update().get(pk=user.pk)
    if not current.is_active:raise ValueError('Inactive account')
    if not current.email_verified:
        current.email_verified=True
        from cwic.subscription_rules055i import snapshot
        now=timezone.now()
        if current.trial_started_at is None and current.trial_expires_at is None and not snapshot(current,now)['paid_access']:
            allow=True
            if getattr(settings,'CW_TRIAL_IDENTITY_ENABLED',False):
                from cwic.trial_identity055e import claim_trial
                allow=claim_trial(current)
            if allow:
                from .business_m09 import current as business_policy
                _,policy=business_policy()
                current.trial_started_at=now;current.trial_duration_days=policy['trial_days']
                current.trial_expires_at=current.trial_started_at+timedelta(days=current.trial_duration_days)
        current.save(update_fields=['email_verified','trial_started_at','trial_duration_days','trial_expires_at'])
    return current

def verification_message(user):
    if user.has_complimentary_access:return 'Email verified. Your complimentary access is active.'
    if user.trial_started_at is None:return 'Email verified. Your permanent Free account is ready. Plus is optional.'
    return f'Email verified. Your {user.trial_duration_days}-day academic trial has started. Free access continues after it ends.'
