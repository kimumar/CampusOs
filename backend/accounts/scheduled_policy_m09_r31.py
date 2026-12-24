"""Durable future owner publication. Due time is a lower bound, never a backdate.
Only a fully successful atomic publication becomes effective. No provider writes.
"""
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent
from cwic.services import record_event
from .models import CampusBusinessSettings, BusinessPolicyM09, StudentUser
from .business_rules_m09 import validate
from .personal_policy_rules_m13 import supported_policy
from .business_forms_m09 import LOCKED_PRICING
from .policy_runtime_m09 import digest

KIND='business.m09_scheduled_policy_r31'
RESULT='business.m09_scheduled_policy_result_r31'


def pending():
    row=DomainEvent.objects.filter(kind=KIND).order_by('-pk').first()
    if row and not DomainEvent.objects.filter(key=f'm09-schedule-result:{row.pk}').exists():return row
    return None


def status():
    row=pending()
    if not row:return None
    return {'id':row.pk,'due':row.payload['due'],'expected':row.payload['expected'],
            'configuration_sha256':row.payload['configuration_sha256']}


def last_result():
    row=DomainEvent.objects.filter(kind=RESULT).order_by('-pk').first()
    return row.payload if row else None


def _lock():
    CampusBusinessSettings.current()
    CampusBusinessSettings.objects.select_for_update().get(pk=1)


@transaction.atomic
def schedule(actor,config,reason,expected,due):
    from .business_m09 import owner,current
    owner(actor);_lock()
    now=timezone.now()
    if due is None or timezone.is_naive(due) or not now<due<=now+timedelta(days=365):raise ValueError('Schedule must be future, with offset, within one year')
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Reason required')
    if pending():raise ValueError('Existing scheduled configuration must be resolved first')
    latest=BusinessPolicyM09.objects.order_by('-pk').first();active,p=current()
    if type(expected) is not int or expected!=(latest.pk if latest else 0) or (latest and latest.pk!=getattr(active,'pk',None)):raise ValueError('Stale or future policy')
    config=supported_policy(validate(config))
    if any(config[k]!=p[k] for k in LOCKED_PRICING):raise ValueError('Subscription pricing is read-only')
    import uuid
    return record_event(key='m09-schedule:'+uuid.uuid4().hex,kind=KIND,payload={'actor':str(actor.pk),'expected':expected,'due':due.isoformat(),'configuration':config,'configuration_sha256':digest(config),'reason':reason.strip()})


def _finish(row,state,**extra):
    return record_event(key=f'm09-schedule-result:{row.pk}',kind=RESULT,payload={'schedule':row.pk,'state':state,**extra})


@transaction.atomic
def cancel(actor,pk,reason):
    from .business_m09 import owner
    owner(actor);_lock();row=pending()
    if not row or row.pk!=pk or not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Schedule or reason invalid')
    return _finish(row,'cancelled',actor=str(actor.pk),reason=reason.strip())


@transaction.atomic
def apply_due():
    from .business_m09 import publish_owner_configuration
    _lock();row=pending()
    if not row:return {'state':'none'}
    p=row.payload;due=parse_datetime(p['due'])
    if due is None or timezone.is_naive(due):raise ValueError('Invalid scheduled timestamp')
    if due>timezone.now():return {'state':'pending','schedule':row.pk}
    try:
        with transaction.atomic():
            config=validate(p['configuration'])
            if digest(config)!=p['configuration_sha256']:raise ValueError('Scheduled fingerprint mismatch')
            actor=StudentUser.objects.get(pk=p['actor'])
            policy=publish_owner_configuration(actor,config,p['reason'],p['expected'],_scheduled_id=row.pk)
            _finish(row,'applied',policy=policy.pk)
            return {'state':'applied','schedule':row.pk,'policy':policy.pk}
    except (ValueError,PermissionError,StudentUser.DoesNotExist) as exc:
        # Business rejection is terminal and auditable; transient DB exceptions
        # propagate, leaving the schedule pending for a later worker run.
        _finish(row,'review',error_class=type(exc).__name__)
        return {'state':'review','schedule':row.pk,'error_class':type(exc).__name__}
