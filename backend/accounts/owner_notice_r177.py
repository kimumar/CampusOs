"""Owner-confirmed in-app service notices; no push, advertising or new worker."""
from django.db import transaction
from django.utils import timezone
from datetime import timedelta
from . import campaigns_r64 as svc
from .business_m09 import owner
from .executive_action_rules_r176 import timestamp
from cwic.models import DomainEvent
KIND='owner_service_notice_r177'

def snapshot(args):
    r=svc.latest(KIND,args['id'])
    return (r.pk,dict(r.payload)) if r else (0,{})

@transaction.atomic
def publish(actor,args,revision,reason):
    owner(actor);svc.lock();old=svc.latest(KIND,args['id']);svc.require_revision(old,revision)
    now=timezone.now()
    if args['withdraw']:
        if not old or old.payload['withdraw']:raise ValueError('Current notice required')
        payload={**old.payload,'withdraw':True,'reason':reason}
    else:
        expiry=timestamp(args['expires_at'])
        if not now<expiry<=now+timedelta(days=30):raise ValueError('Bounded notice expiry required')
        payload={**args,'reason':reason}
    return svc.append(KIND,args['id'],payload,actor)

def visible(now):
    from django.db.models import OuterRef,Subquery
    from .remote_m11_r12 import permits_notification
    if not permits_notification('service_notice'):return []
    q=DomainEvent.objects.filter(kind=svc.PREFIX+KIND)
    newest=q.filter(payload__identity=OuterRef('payload__identity')).order_by('-pk').values('pk')[:1]
    return [{'key':f'service_notice:{r.pk}','kind':'service_notice','title':r.payload['title'],'body':r.payload['body'],'at':r.created_at,'expires_at':timestamp(r.payload['expires_at']),'path':''} for r in q.filter(pk=Subquery(newest),payload__withdraw=False,created_at__gte=now-timedelta(days=30)).order_by('-pk')[:30] if timestamp(r.payload['expires_at'])>now]
