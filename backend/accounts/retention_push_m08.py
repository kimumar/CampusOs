"""Optional academic reminder delivery, separate from in-app consent.
Default disabled. A published optional-study-push policy and explicit consent
are required, plus current in-app opt-in, a trusted push endpoint, and explicit
remote-notification settings. One attempted delivery per account per seven days.
Never sends personal academic information or issues rewards.
"""
import os
from datetime import timedelta,timezone as dt_timezone
from django.conf import settings
from django.db import transaction
from django.db.models import OuterRef,Subquery,CharField
from django.db.models.functions import Cast,Replace
from django.db.models import Value
from uuid import uuid4
from django.utils import timezone
from accounts.models import StudentUser,GrowthConsentM03
from accounts.worker_run056y import checkpoint
from cwic.access056 import allowed
from cwic.consent055n import purpose_allowed
from cwic.models import DomainEvent,NotificationPreference,OptionalConsent055n,PolicyDocument,PushEndpoint
from cwic.push054 import configured,credentials,send

PURPOSE='optional-study-push'
KIND='academic.retention_push_attempt'

def enabled():
    from .remote_m11_r12 import current
    config=current()[1]
    return os.environ.get('CW_RETENTION_PUSH_ENABLED','0')=='1' and not settings.DEBUG and getattr(settings,'CW_TRUST_REQUIRED',False) and configured() and config['retention_push_enabled'] and 'academic' not in config['disabled_notifications']

def eligible(user,now):
    if not allowed(user,'account',now) or user.is_staff or user.is_superuser or not purpose_allowed(user,PURPOSE):return False
    from .remote_enforcement_m11_r36 import permits_feature_content
    if not permits_feature_content(user,'challenges',now):return False
    row=GrowthConsentM03.objects.filter(user=user,opted_in=True,prompt_code='return_focus',last_activity_at__lte=now-timedelta(days=3)).first()
    if not row:return False
    pref=NotificationPreference.objects.filter(user=user,remote_enabled=True).first()
    if not pref:return False # no inferred remote permission
    start,end=pref.quiet_start_utc,pref.quiet_end_utc
    utc=now.astimezone(dt_timezone.utc);minute=utc.hour*60+utc.minute
    if (start is None)!=(end is None):return False
    if start is not None and (start==end or (start<=minute<end if start<end else minute>=start or minute<end)):return False
    return True

def endpoints(user,now):
    return PushEndpoint.objects.filter(active=True,session__user=user,session__revoked_at__isnull=True,session__expires_at__gt=now,session__device__revoked_at__isnull=True).order_by('-pk')

def cooldown_events(now):
    # Exclude by positive PK membership, not JSON negation: historical rows
    # with missing/null state still count conservatively.
    recent=DomainEvent.objects.filter(kind=KIND,created_at__gte=now-timedelta(days=7))
    return recent.exclude(pk__in=recent.filter(payload__state='pre_send_cancelled').values('pk'))

def deliver(limit=20):
    if not enabled():return {'enabled':False,'sent':0}
    if type(limit) is not int or not 1<=limit<=20:raise ValueError('Invalid academic reminder batch')
    now=timezone.now();doc=PolicyDocument.objects.filter(key=PURPOSE,published_at__lte=now).order_by('-version').first()
    if not doc:return {'enabled':True,'sent':0,'reason':'no approved optional policy'}
    latest=OptionalConsent055n.objects.filter(user_id=OuterRef('user_id'),document=doc).order_by('-pk').values('granted')[:1]
    # Keep a durable rolling seven-day attempt limit, including failed or ambiguous sends.
    # SQLite stores UUIDs without hyphens; normalize both sides for a portable match.
    from django.db.models.fields.json import KeyTextTransform
    attempted=cooldown_events(now).annotate(normalized_user=Replace(KeyTextTransform('user','payload'),Value('-'),Value(''))).filter(normalized_user=Replace(Cast(OuterRef('user_id'),CharField()),Value('-'),Value('')))
    from django.db.models import Exists
    rows=GrowthConsentM03.objects.filter(opted_in=True,prompt_code='return_focus',last_activity_at__lte=now-timedelta(days=3)).annotate(permission=Subquery(latest),attempted=Exists(attempted)).filter(permission=True,attempted=False).order_by('last_activity_at','pk')
    # Per-user locked check below remains authoritative.
    result={'enabled':True,'attempted':0,'sent':0,'failed':0}
    for uid in list(rows.values_list('user_id',flat=True)[:limit*5]):
        if result['attempted']>=limit:break
        checkpoint();now=timezone.now()
        with transaction.atomic():
            user=StudentUser.objects.select_for_update().filter(pk=uid).first()
            if not user or not eligible(user,now) or cooldown_events(now).filter(payload__user=str(uid)).exists():continue
            endpoint=endpoints(user,now).first()
            if not endpoint or (endpoint.last_sent_at and endpoint.last_sent_at>now-timedelta(minutes=15)):continue
            event=DomainEvent.objects.create(key=f'academic-retention-push:{uid}:{uuid4().hex}',kind=KIND,payload={'user':str(uid),'state':'attempt_reserved'})
        # Commit reservation before network. A process crash cannot cause automatic replay.
        result['attempted']+=1
        send_started=False
        try:
            from accounts.provider_credit_r94 import reserve, CreditDenied
            # Reserve one shared FCM attempt before acquiring credentials. Do not
            # refund uncertain credits or hold user/endpoint locks during I/O.
            checkpoint();reserve('fcm_wake')
            user=StudentUser.objects.filter(pk=uid).first();now=timezone.now()
            if not enabled() or not user or not eligible(user,now):continue
            endpoint=endpoints(user,now).filter(pk=endpoint.pk).first()
            if not endpoint or (endpoint.last_sent_at and endpoint.last_sent_at>now-timedelta(minutes=15)):continue
            token=endpoint.token
            checkpoint();project,access=credentials()
            # Consent or endpoint changes during credential acquisition prevent send.
            now=timezone.now();user=StudentUser.objects.filter(pk=uid).first()
            if not enabled() or not user or not eligible(user,now) or not endpoints(user,now).filter(pk=endpoint.pk,token=token).exists():continue
            checkpoint()
            # Mark the exact point at which the external delivery can occur.
            # An uncertain crash remains subject to cooldown.
            if DomainEvent.objects.filter(pk=event.pk,payload__state='attempt_reserved').update(payload={**event.payload,'state':'send_started'})!=1:
                raise RuntimeError('Delivery reservation no longer current')
            send_started=True
            if send(token,project,access):
                PushEndpoint.objects.filter(pk=endpoint.pk,token=token,active=True).update(last_sent_at=now)
                result['sent']+=1
            else:
                PushEndpoint.objects.filter(pk=endpoint.pk,token=token).update(active=False)
                result['failed']+=1
        except CreditDenied:
            result['deferred_budget']=True
            break
        except Exception as exc:
            from accounts.worker_run056y import WorkerStop
            if isinstance(exc,WorkerStop):raise
            result['failed']+=1
        finally:
            if not send_started:
                DomainEvent.objects.filter(pk=event.pk,payload__state='attempt_reserved').update(payload={**event.payload,'state':'pre_send_cancelled'})
        if result['attempted']>=limit:break
    return result
