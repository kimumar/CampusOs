"""Capture attribution in the same transaction as initial student registration."""
from django.db import transaction
from django.utils import timezone
from .models import (AmbassadorAppointmentM12,CampusBusinessSettings,ReferralAttribution,
                     ReferralPolicyBindingM13,StudentReferralAttribution,StudentUser)
from .business_m09 import institution_eligible,audit,verified_student
from .attribution_rules_m13 import binding_terms


@transaction.atomic
def register_referral(user, referrer):
    # Same lock order as appointment lifecycle. Never infer a historical appointment.
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    referrer=StudentUser.objects.select_for_update().get(pk=referrer.pk)
    if user.pk==referrer.pk or ReferralAttribution.objects.filter(user=user).exists():raise ValueError('Conflicting attribution')
    if StudentReferralAttribution.objects.filter(user=user).exists():raise ValueError('Attribution already exists; no retrospective binding')
    # All registration channels share this locked final check. Never let stale
    # invite codes for suspended/unverified/staff referrers prevent registration.
    if not verified_student(referrer):
        audit('referral_ineligible_at_registration',{'account':str(user.pk)})
        return None
    if StudentReferralAttribution.objects.filter(user=referrer,referrer=user).exists():
        raise ValueError('Reciprocal referral denied')
    a=AmbassadorAppointmentM12.objects.select_for_update().filter(user=referrer,state='active').first()
    now=timezone.now()
    kind,config=binding_terms(a.policy.configuration if a and a.policy_id else None,
        active=bool(a),verified=bool(a and institution_eligible(a)),service_until=a.service_until if a else None,
        at=now,accepted_at=a.accepted_at if a else None,activated_at=a.activated_at if a else None)
    from .personal_policy_m13 import for_binding
    activation=for_binding(kind,a.policy_id if kind=='ambassador' else None)
    if activation and kind=='ordinary':
        from .policy_invalidation_m09_r33 import assert_ordinary_binding_current
        try:assert_ordinary_binding_current(activation)
        except ValueError:
            activation=None
            audit('prospective_referral_policy_review',{'user':str(user.pk)})
    if activation:config=activation.policy.configuration
    elif kind=='ordinary':
        # Record actual prospective terms even if cash is disabled. No implicit
        # activation is granted; later legacy fallback cannot substitute old rates.
        from .personal_policy_m13 import owner_terms_at
        config=owner_terms_at(now)
    attribution=StudentReferralAttribution.objects.create(user=user,referrer=referrer)
    binding=ReferralPolicyBindingM13.objects.create(attribution=attribution,kind=kind,configuration=config,
        appointment=a if kind=='ambassador' else None,policy_id=a.policy_id if kind=='ambassador' else None,bound_at=now,personal_activation=activation)
    audit('referral_policy_bound',{'binding':binding.pk,'attribution':attribution.pk,'kind':kind,'policy':binding.policy_id})
    return attribution
