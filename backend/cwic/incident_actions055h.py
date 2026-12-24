"""Bounded security repair and owner-authorized containment, never automatic bans."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from .models import SecurityIncident,TrustedSession,DomainEvent,PushEndpoint
from .account_trust055e import bump_entitlement

@transaction.atomic
def contain(incident,actor,reason):
    # Caller must independently enforce recent MFA; this service additionally requires an active owner.
    if not actor.is_active or not actor.is_superuser:raise ValueError("Owner authorization required")
    # Lock account before sessions.
    user=get_user_model().objects.select_for_update().get(pk=incident.account_id)
    key='trust:contain:'+str(incident.pk)
    if DomainEvent.objects.filter(key=key).exists():return False
    count=TrustedSession.objects.filter(user=user,revoked_at__isnull=True).update(revoked_at=timezone.now())
    from .restore_r109 import revoke_restore
    revoke_restore(user)
    from accounts.models import LegacyMobileSession
    LegacyMobileSession.objects.filter(user=user,revoked_at__isnull=True).update(revoked_at=timezone.now())
    bump_entitlement(user)
    DomainEvent.objects.create(key=key,kind='trust.incident_contained',payload={'incident':incident.pk,'account':str(user.pk),'actor':str(actor.pk),'sessions':count,'reason':reason})
    return True

def remediate(limit=100):
    if not getattr(settings,'CW_TRUST_ENABLED',False):return {'disabled':True}
    if type(limit) is not int or not 1<=limit<=500:raise ValueError('Invalid repair bound')
    # Only inconsistent online sessions whose device/account is already invalid.
    invalid=Q(device__revoked_at__isnull=False)|Q(user__is_active=False)|Q(user__email_verified=False)
    accounts=list(TrustedSession.objects.filter(invalid,revoked_at__isnull=True).order_by('user_id').values_list('user_id',flat=True).distinct()[:limit])
    repaired=0
    for uid in accounts:
        with transaction.atomic():
            user=get_user_model().objects.select_for_update().filter(pk=uid).first()
            if not user:continue
            n=TrustedSession.objects.filter(invalid,user=user,revoked_at__isnull=True).update(revoked_at=timezone.now())
            if n:
                bump_entitlement(user);repaired+=n
                import secrets
                DomainEvent.objects.create(key='trust:repair:'+secrets.token_hex(16),kind='trust.invalid_session_repaired',payload={'account':str(uid),'sessions':n})
    # Escalate high-priority open incidents into a durable owner-visible event once.
    from django.db.models import Exists,OuterRef,Value
    from django.db.models.functions import Cast,Concat
    from django.db.models import CharField
    candidates=SecurityIncident.objects.filter(score__gte=8,status__in=['open','reviewing']).annotate(esc_key=Concat(Value('trust:escalate:'),Cast('pk',output_field=CharField()))).annotate(sent=Exists(DomainEvent.objects.filter(key=OuterRef('esc_key')))).filter(sent=False).order_by('-score','pk')[:limit]
    escalated=0
    for incident in candidates:
        _,created=DomainEvent.objects.get_or_create(key='trust:escalate:'+str(incident.pk),defaults={'kind':'trust.incident_escalated','payload':{'incident':incident.pk,'account':str(incident.account_id),'score':incident.score}})
        escalated+=int(created)
    # Expired online sessions are already unusable. Retire their rows under the
    # same account lock as session creation, without shortening offline rights.
    now=timezone.now();expired=0
    expired_accounts=list(TrustedSession.objects.filter(revoked_at__isnull=True,expires_at__lte=now).order_by('user_id').values_list('user_id',flat=True).distinct()[:limit])
    for uid in expired_accounts:
        with transaction.atomic():
            user=get_user_model().objects.select_for_update().filter(pk=uid).first()
            if user:expired+=TrustedSession.objects.filter(user=user,revoked_at__isnull=True,expires_at__lte=now).update(revoked_at=now)
    invalid_push=Q(session__revoked_at__isnull=False)|Q(session__expires_at__lte=now)|Q(session__device__revoked_at__isnull=False)|Q(session__user__is_active=False)|Q(session__user__email_verified=False)
    # Recheck at update: the selected IDs may have changed while the job ran.
    ids=list(PushEndpoint.objects.filter(invalid_push,active=True).order_by('pk').values_list('pk',flat=True)[:limit])
    retired_push=PushEndpoint.objects.filter(invalid_push,active=True,pk__in=ids).update(active=False,updated_at=now)
    return {'sessions_repaired':repaired,'incidents_escalated':escalated,'expired_sessions_retired':expired,'inactive_push_endpoints':retired_push}
