"""Shared opportunity deadline events, not per-recipient notification records."""
from .career_visibility056 import visible
from datetime import timedelta
from django.db.models import Exists,OuterRef,Value,CharField
from django.db.models.functions import Cast,Concat
from django.utils import timezone
from .models import DomainEvent,Opportunity,OpportunityApplication
from .services import record_event

def schedule_deadlines(limit=100):
    if type(limit) is not int or not 1<=limit<=500:raise ValueError('Invalid limit')
    now=timezone.now()
    # One event per recorded deadline revision; changes can wake the inbox again.
    # Existing v1 events remain immutable; the first v2 scan can emit one new hint.
    candidates=visible(now).filter(deadline__gt=now,deadline__lte=now+timedelta(days=7)).annotate(
        interested=Exists(OpportunityApplication.objects.filter(opportunity_id=OuterRef('pk'),status__in=['saved','preparing'])),
        event_key=Concat(Value('opportunity.deadline.v2:'),Cast('pk',CharField()),Value(':'),Cast('deadline',CharField()))).filter(interested=True).filter(~Exists(DomainEvent.objects.filter(key=OuterRef('event_key')))).order_by('deadline','pk')
    count=0
    for item in candidates[:limit]:
        record_event(key=item.event_key,kind='opportunity.deadline.approaching',payload={'opportunity_id':item.pk,'deadline':item.deadline.isoformat()});count+=1
    return {'shared_deadline_events':count}
