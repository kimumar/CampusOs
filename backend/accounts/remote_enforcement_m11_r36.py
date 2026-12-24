"""Canonical online policy after authenticated identity; preserve recovery routes."""
from .remote_enforcement_rules_r36 import route_feature, required_legal_keys, ACADEMIC_SWITCHES, community_creation, rights_action


def pending_required(user,keys):
    from .legal_acceptance_m11_r35 import documents
    from cwic.models import PolicyAcceptance
    ids=[row.pk for row in documents() if row.key in keys]
    if not ids:return False
    return PolicyAcceptance.objects.filter(user=user,document_id__in=ids).count()!=len(ids)


def enforce(request,user):
    from rest_framework.exceptions import PermissionDenied, APIException
    data=getattr(request,'data',None) if request.method=='POST' and request.path=='/api/v1/auth/growth/goals/' else None
    if rights_action(request.path,request.method,data):
        return  # Owning handler still verifies identity, resource and audience.
    keys=required_legal_keys(request.path)
    if keys and pending_required(user,keys):
        raise PermissionDenied({'detail':'Review and acknowledge the current published policies before using this feature.','code':'legal_reacceptance_required'})
    feature=route_feature(request.path)
    if feature:
        from cwic.access056 import allowed
        if not allowed(user,feature):
            raise PermissionDenied({'detail':'This feature is unavailable under the current access policy.','code':'remote_feature_disabled'})
    if request.method=='POST' and request.path.startswith('/api/v1/cwic/') and community_creation(request.path,request.method,getattr(request,'data',None)):
        from .remote_m11_r12 import current
        if not current()[1]['community_writes_enabled']:
            exc=APIException({'detail':'New community content is temporarily paused.','code':'community_writes_paused'})
            exc.status_code=503
            raise exc


def permits_feature_content(user,feature,now=None):
    """Shared read-side policy for indirect feeds, search and push delivery."""
    from cwic.access056 import allowed
    from .remote_enforcement_rules_r36 import feature_legal_keys
    if feature in ('circles','connect_integration'):
        from .assessment_guard_r147 import active
        if active(user,now,protected_only=True):return False
    return allowed(user,feature,now) and not pending_required(user,feature_legal_keys(feature))


def fresh_content_state(user, feature, *, paid=None, rights=False):
    """Refresh identity and canonical policy at a student content boundary.

    Account-owned recovery is deliberately exempt from feature/legal restrictions.
    A caller may pin a tier for a tier-specific result, but never grant it.
    """
    from accounts.models import StudentUser
    from cwic.access056 import decisions
    from accounts.closure_rules_r40 import feature_allowed
    from .remote_enforcement_rules_r36 import ACADEMIC_SWITCHES, feature_legal_keys
    if not getattr(user, 'is_authenticated', False):
        return None
    current = StudentUser.objects.filter(pk=user.pk, is_active=True, email_verified=True).first()
    if current is None:
        return None
    state = decisions(current)
    if rights:
        return state if feature == 'account' and state['features'].get('account') else None
    if current.is_staff or current.is_superuser:
        return None
    if not feature_allowed(state, feature, ACADEMIC_SWITCHES) or pending_required(current, feature_legal_keys(feature)):
        return None
    if feature in ('circles','connect_integration'):
        from .assessment_guard_r147 import active
        if active(current,protected_only=True):return None
    if paid is not None and state['paid_access'] is not paid:
        return None
    return state
