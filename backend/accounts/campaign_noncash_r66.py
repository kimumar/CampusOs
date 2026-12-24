"""Reviewed noncash fulfillment: record actual delivery, never fabricate awards.
Authoritative competition adjudication remains Group D. No cash or Plus grant.
"""
from uuid import UUID
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from cwic.services import record_event
from .commercial_collection_m15 import gate,lock
from .models import StudentUser
from .campaign_rules_r64 import text
from . import campaign_finance_r65 as finance, campaigns_r64 as svc
from .campaign_checkout_r66 import billing,provider_hold

AWARD='finance.campaign_noncash_award_r66'
FULFILLED='finance.campaign_noncash_fulfilled_r66'

@transaction.atomic
def approve(actor,identity,winner_id,description,digest,attested):
    gate(actor);lock();winner=str(UUID(str(winner_id)));c,invoice=billing(identity)
    if not c or not invoice or c.payload['terms']['kind']!='challenge' or c.payload['state']!='closed' or parse_datetime(c.payload['ends_at'])>timezone.now() or attested is not True or not svc.funding(c.payload)[0]:raise ValueError('Fully funded ended challenge required')
    if not StudentUser.objects.filter(pk=winner,is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists():raise ValueError('Verified winner required')
    description=text(description,240)
    from .group_d_r70 import authorize_award
    authorize_award(identity,winner,noncash=description)
    key=f'r66-noncash-award:{identity}:{winner}'
    old=DomainEvent.objects.filter(key=key,kind=AWARD).first()
    if old:
        if (old.payload['description'],old.payload['evidence'],old.payload['invoice'],old.payload.get('route','direct'))!=(description,digest,invoice.pk,invoice.payload.get('route','direct')):raise ValueError('Conflicting award')
        source_evidence(digest);return old
    check(actor,'Reviewed signed noncash award',timezone.now(),digest);finance.evidence(digest)
    return record_event(key=key,kind=AWARD,payload={'campaign':identity,'invoice':invoice.pk,**({'route':'m15'} if invoice.payload.get('route')=='m15' else {}),'winner':winner,'description':description,'evidence':digest,'actor':str(actor.pk)})

@transaction.atomic
def fulfil(actor,identity,award_id,digest,attested):
    gate(actor);lock();a=DomainEvent.objects.get(pk=award_id,kind=AWARD,payload__campaign=identity)
    _,invoice=billing(identity)
    if not invoice or provider_hold(identity) or a.payload.get('route','direct')!=invoice.payload.get('route','direct') or a.payload['invoice']!=invoice.pk or attested is not True:raise ValueError('Independent delivery evidence required')
    source_evidence(a.payload['evidence']);key=f'r66-noncash-fulfilled:{a.pk}'
    old=DomainEvent.objects.filter(key=key,kind=FULFILLED).first()
    if old:
        if old.payload['evidence']!=digest:raise ValueError('Conflicting fulfillment')
        source_evidence(digest);return old
    from .group_d_r70 import authorize_award
    authorize_award(identity,a.payload['winner'],noncash=a.payload['description'])
    check(actor,'Reviewed noncash prize handover',timezone.now(),digest);finance.evidence(digest)
    return record_event(key=key,kind=FULFILLED,payload={'campaign':identity,'award':a.pk,'evidence':digest,'actor':str(actor.pk)})


def summary(identity):
    rows=[]
    for a in DomainEvent.objects.filter(kind=AWARD,payload__campaign=identity).order_by('pk'):
        _,invoice=billing(identity)
        if a.payload['invoice']!=invoice.pk or a.payload.get('route','direct')!=invoice.payload.get('route','direct'):raise ValueError('Conflicting noncash billing identity')
        source_evidence(a.payload['evidence']);f=DomainEvent.objects.filter(key=f'r66-noncash-fulfilled:{a.pk}',kind=FULFILLED).first()
        if f:
            if f.payload['campaign']!=identity or f.payload['award']!=a.pk:raise ValueError('Conflicting fulfilment identity')
            source_evidence(f.payload['evidence'])
        rows.append({'id':a.pk,'description':a.payload['description'],'fulfilled':bool(f)})
    return rows
