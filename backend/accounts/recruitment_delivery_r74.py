"""Voluntary recruitment discovery, not a conventional ad or paid verification.
Never changes organic search order. One eligible funded job on explicit request.
"""
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.core.exceptions import ObjectDoesNotExist
from cwic.models import DomainEvent, AcademicMembership
from cwic.services import record_event
from uuid import uuid4
from zoneinfo import ZoneInfo
from datetime import timedelta
from campus_gigs.policy import premium_eligible
from . import campaigns_r64 as svc
from .campaign_delivery_r65 import identity,SERVED,CLICK
from .employer_publication_r74 import require_campaign


def enabled():
    # Reuse explicit owner category switch; separate deployment opt-in is mandatory.
    from .group_f_r75 import activation_ready
    if not activation_ready():return False
    switch=svc.latest('switch','employer')
    return bool(getattr(settings,'CW_GROUP_E_RELEASE_ACCEPTED',False) and getattr(settings,'CW_EMPLOYER_RECRUITMENT_ENABLED',False) and switch and switch.payload['enabled'])


def allowed(user,row,now):
    from .group_f_r75 import privacy_ready
    d=row.payload
    if not privacy_ready(user) or not enabled() or not premium_eligible(user) or not user.is_active or not user.email_verified or d['terms']['kind']!='employer':return False
    if d.get('university') and not AcademicMembership.objects.filter(user=user,verified=True,unit__university_id=d['university']).exists():return False
    try:return bool(require_campaign(d,now) and svc.delivery_ready(d,now))
    except (ValueError,KeyError,TypeError,ObjectDoesNotExist):return False


@transaction.atomic
def serve(user,eligible):
    svc.lock();now=timezone.now();day=now.astimezone(ZoneInfo('Africa/Lagos')).date().isoformat();viewer=identity(user,day)
    if not premium_eligible(user) or not enabled() or DomainEvent.objects.filter(kind=SERVED,payload__viewer=viewer,payload__day=day,created_at__gte=now-timedelta(days=2)).count()>=3:return None
    for row in svc.rows('campaign',limit=200):
        d=row.payload
        if not allowed(user,row,now):continue
        job=eligible.filter(pk=d['job']).first()
        if not job or DomainEvent.objects.filter(kind=SERVED,payload__campaign=d['identity'],payload__viewer=viewer,payload__day=day,created_at__gte=now-timedelta(days=2)).count()>=d['terms']['frequency']:continue
        if not allowed(user,row,timezone.now()):return None
        token=uuid4().hex
        record_event(key='campaign-served:'+token,kind=SERVED,payload={'campaign':d['identity'],'viewer':viewer,'day':day,'revision':row.pk,'placement':'gigs_opt_in','job':job.pk})
        if not allowed(user,row,timezone.now()):
            transaction.set_rollback(True);return None
        return job,token
    return None


@transaction.atomic
def click(user,job,token):
    from datetime import timedelta
    if not isinstance(token,str) or len(token)!=32:raise ValueError('Invalid promotion token')
    svc.lock();now=timezone.now();row=DomainEvent.objects.filter(kind=SERVED,key='campaign-served:'+token).first()
    if not row or row.payload.get('placement')!='gigs_opt_in' or row.payload.get('job')!=job.pk or now-row.created_at>timedelta(hours=24) or row.payload['viewer']!=identity(user,row.payload['day']):raise ValueError('Invalid promotion interaction')
    c=svc.latest('campaign',row.payload['campaign'])
    if not c or c.pk!=row.payload['revision'] or not allowed(user,c,now):raise ValueError('Promotion no longer available')
    result=record_event(key='campaign-click:'+token,kind=CLICK,payload={'campaign':row.payload['campaign'],'served':row.pk})
    if not allowed(user,c,timezone.now()):raise ValueError('Promotion no longer available')
    return result
