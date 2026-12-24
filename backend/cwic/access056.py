"""Canonical online feature decision: subscription + existing scoped switches.
Not a substitute for resource ownership, academic audience or owner authorization.
"""
from django.conf import settings
from django.utils import timezone
from .subscription_rules055i import snapshot, aware_datetime


def decisions(user, now=None):
    now=timezone.now() if now is None else now
    result = snapshot(user, now)
    if aware_datetime(now) is None:
        return {**result, 'paid_features': ['gigs','opportunities'], 'maintenance_mode': True, 'remote_disabled_features': []}
    from accounts.business_m09 import current as business_policy
    _,policy=business_policy(now)
    full = getattr(settings, 'CWIC_CANDIDATE_ENABLED', False)
    opportunity = full or getattr(settings, 'CW_OPPORTUNITIES_ENABLED', False)
    if not opportunity:
        result['features']['opportunities'] = False
    # The versioned owner matrix is authoritative for tier assignment. Existing
    # code catalogue remains the allow-list; scoped switches can only restrict.
    if result['state']!='unverified':
        for key,tier in policy['feature_tiers'].items():
            result['features'][key]=(tier=='free' or (tier=='academic' and result['academic_access']) or (tier=='paid' and result['paid_access']))
    if result['state']!='unverified':
        # M24 separates academic access from the premium entitlement flag.
        for key in ('academics','pulse','connect_integration','cv'):
            result['features'][key]=True
        for key in ('gigs','opportunities'):
            result['features'][key]=bool(result['paid_access'])
    if not opportunity:result['features']['opportunities']=False
    result['paid_features']=sorted((set(k for k,v in policy['feature_tiers'].items() if v=='paid')-{'academics','pulse','connect_integration','cv'})|{'gigs','opportunities'})
    result['maintenance_mode']=policy['maintenance_mode']
    if policy['maintenance_mode']:
        result['academic_access']=False
        for key in result['features']:
            if key!='account':result['features'][key]=False
    if not result['features']['account']:
        return result
    from django.db.models import Q
    from .models import AcademicMembership, ClassMembershipR182, FeatureSwitch
    from .governance054 import FEATURES
    membership = AcademicMembership.objects.filter(user=user, verified=True).values('unit__university_id')
    disabled = FeatureSwitch.objects.filter(enabled=False, feature__in=FEATURES).filter(
        Q(university__isnull=True) | Q(university_id__in=membership)).values_list('feature', flat=True)
    disabled=set(disabled)
    class_scope=ClassMembershipR182.objects.filter(user=user).values('unit__university_id')
    disabled.update(FeatureSwitch.objects.filter(enabled=False,feature__in=('connect','connect_integration'),university_id__in=class_scope).values_list('feature',flat=True))
    result['remote_disabled_features']=sorted(disabled)
    if 'academics' in disabled:
        result['academic_access']=False
    from accounts.closure_rules_r40 import restrict_features
    result['features']=restrict_features(result['features'],policy['feature_tiers'],disabled)
    return result


def allowed(user, feature, now=None):
    from .feature_catalogue056 import BY_KEY
    from accounts.remote_enforcement_rules_r36 import ACADEMIC_SWITCHES
    if feature not in BY_KEY and feature not in ACADEMIC_SWITCHES:return False
    from accounts.closure_rules_r40 import feature_allowed
    return feature_allowed(decisions(user,now),feature,ACADEMIC_SWITCHES)
