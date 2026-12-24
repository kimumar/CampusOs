"""M24 daily Pulse includes verified Free and Plus accounts; switches restrict both.
Keep the aggregate queryset aligned with the canonical single-account projection,
without a per-student entitlement/refund query or exposing participant counts.
"""
from django.utils import timezone
from .models import StudentUser
from cwic.access056 import allowed


def is_eligible(user):
    return allowed(user, 'pulse', timezone.now())


def eligible_users():
    from accounts.business_m09 import current
    from cwic.models import AcademicMembership, FeatureSwitch
    _, policy = current(timezone.now())
    users = StudentUser.objects.filter(email_verified=True, is_active=True)
    if policy['maintenance_mode']:
        return users.none()
    # The canonical M24 override makes Pulse available to all verified accounts.
    # Academic-wide disabling cascades only where the published tier is academic.
    features = ['pulse']
    if policy['feature_tiers'].get('pulse') == 'academic':
        features.append('academics')
    disabled = FeatureSwitch.objects.filter(enabled=False, feature__in=features)
    if disabled.filter(university__isnull=True).exists():
        return users.none()
    excluded = AcademicMembership.objects.filter(verified=True,
        unit__university_id__in=disabled.values('university_id')).values('user_id')
    return users.exclude(pk__in=excluded)
