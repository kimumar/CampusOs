"""Extend DomainEvent with durable per-consumer database-only processing.
Handlers must use the default DB transaction, be bounded and must not make network,
filesystem, payout or other irreversible external calls. No new worker or provider.
A consumer name is permanent: never reuse it for different side effects.
"""
from datetime import timedelta
import secrets
from django.db import transaction
from django.db.models import Exists,OuterRef,Q,F,Count
from django.utils import timezone
from .models import DomainEvent,EventDelivery056
from .pressure_r116 import available_queue_slots
from .event_rules056 import consumer_name,batch_limit,failure_delay,MAX_ATTEMPTS,LEASE_SECONDS


@transaction.atomic
def enroll(consumer,kinds,limit=50):
    consumer_name(consumer);batch_limit(limit)
    if not isinstance(kinds,(tuple,list,frozenset,set)) or not 1<=len(kinds)<=50 or any(not isinstance(k,str) or not 1<=len(k)<=100 for k in kinds):raise ValueError('Explicit event kinds required')
    # Both enrollment and dead-receipt replay use the same database lock.
    # Existing over-cap legacy queues can drain; no durable event is dropped.
    from .resource_admission_r119 import lock
    lock('queue:'+consumer)
    active=EventDelivery056.objects.filter(consumer=consumer,status__in=('pending','running')).order_by().values_list('pk',flat=True)[:500]
    limit=available_queue_slots(len(list(active)),limit)
    if not limit:return 0
    # Anti-join rather than high-water cursor: late-committing events are not lost.
    exists=EventDelivery056.objects.filter(event_id=OuterRef('pk'),consumer=consumer)
    ids=DomainEvent.objects.filter(kind__in=kinds).filter(~Exists(exists)).order_by('pk').values_list('pk',flat=True)[:limit]
    return sum(EventDelivery056.objects.get_or_create(event_id=pk,consumer=consumer)[1] for pk in list(ids))


def due(consumer,now):
    return EventDelivery056.objects.filter(consumer=consumer).filter(Q(status='pending',next_due__lte=now)|Q(status='running',lease_until__lte=now))


def claim(consumer,now=None):
    consumer_name(consumer);now=now or timezone.now()
    # An abandoned last attempt becomes dead rather than retrying forever.
    exhausted=list(due(consumer,now).filter(attempts__gte=MAX_ATTEMPTS).order_by('pk').values_list('pk',flat=True)[:50])
    due(consumer,now).filter(pk__in=exhausted,attempts__gte=MAX_ATTEMPTS).update(status='dead',lease_id='',lease_until=None,last_error='AttemptLimit')
    candidates=list(due(consumer,now).filter(attempts__lt=MAX_ATTEMPTS).order_by('next_due','pk').values_list('pk',flat=True)[:10])
    for pk in candidates:
        lease=secrets.token_hex(16)
        if due(consumer,now).filter(pk=pk,attempts__lt=MAX_ATTEMPTS).update(status='running',attempts=F('attempts')+1,lease_id=lease,lease_until=now+timedelta(seconds=LEASE_SECONDS))==1:
            return pk,lease
    return None


def process(claimed,handler):
    """Fence stale claims; commit handler DB effects and success together."""
    pk,lease=claimed
    try:
        with transaction.atomic():
            row=EventDelivery056.objects.select_for_update().select_related('event').filter(pk=pk,status='running',lease_id=lease,lease_until__gt=timezone.now()).first()
            if row is None:return 'stale'
            handler(row.event)
            if row.lease_until<=timezone.now():raise RuntimeError('Event delivery lease expired')
            row.status='done';row.completed_at=timezone.now();row.lease_id='';row.lease_until=None;row.last_error=''
            row.save(update_fields=['status','completed_at','lease_id','lease_until','last_error'])
            return 'done'
    except Exception as exc:
        from accounts.worker_run056y import WorkerStop
        if isinstance(exc,WorkerStop):raise
        # The atomic handler was rolled back. Do not leak its exception message.
        with transaction.atomic():
            row=EventDelivery056.objects.select_for_update().filter(pk=pk,status='running',lease_id=lease,lease_until__gt=timezone.now()).first()
            if row is None:return 'stale'
            delay=failure_delay(row.attempts)
            row.status='dead' if delay is None else 'pending';row.next_due=timezone.now()+timedelta(seconds=delay or 0)
            row.lease_id='';row.lease_until=None;row.last_error=type(exc).__name__[:100]
            row.save(update_fields=['status','next_due','lease_id','lease_until','last_error'])
            return row.status


def drain(consumer,handlers,limit=50):
    """Explicit mapping of event kind -> version -> DB-only handler."""
    batch_limit(limit);consumer_name(consumer)
    enroll(consumer,tuple(handlers),limit)
    def dispatch(event):
        fn=handlers.get(event.kind,{}).get(event.version)
        if not callable(fn):raise ValueError('Unsupported event contract')
        fn(event)
    result={'done':0,'pending':0,'dead':0,'stale':0}
    for _ in range(limit):
        item=claim(consumer)
        if item is None:break
        result[process(item,dispatch)]+=1
    return result


@transaction.atomic
def replay_dead(pk,consumer):
    """Internal recovery primitive. Future owner endpoint must authorize/audit it.
    Never replays completed events. Existing event identity and payload stay intact.
    """
    consumer_name(consumer)
    from .resource_admission_r119 import lock
    lock('queue:'+consumer)
    active=EventDelivery056.objects.filter(consumer=consumer,status__in=('pending','running')).order_by().values_list('pk',flat=True)[:500]
    if not available_queue_slots(len(list(active)),1):return False
    return EventDelivery056.objects.filter(pk=pk,consumer=consumer,status='dead').update(status='pending',attempts=0,next_due=timezone.now(),last_error='',lease_id='',lease_until=None)==1


def summary():
    return list(EventDelivery056.objects.values('consumer','status').annotate(count=Count('pk')).order_by('consumer','status'))
