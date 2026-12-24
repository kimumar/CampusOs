"""Exact reviewed sponsorship allocations to the existing shared OPay clearing batch.

The input is an internal owner review, never a merchant API response. A tranche
only reserves already verified proceeds; delivery waits for full gross funding.
No new activation switch or external provider call.
"""
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, JournalEntry
from cwic.services import post_journal, record_event
from cwic.finance055k import source_evidence
from .models import SponsorshipAgreementM05 as Agreement
from . import opay_sponsor_m51a as sponsor, opay_live_m51a as live
from .opay_grouped_rules_r350 import require_allocation
from .sponsorship_rules_m05 import contract_total, monthly_end

RECEIPT='finance.opay_sponsor_grouped_receipt_r351'
ALLOCATION='finance.opay_sponsor_grouped_allocation_r351'


def events(row):
    return DomainEvent.objects.filter(kind=ALLOCATION,payload__agreement=row.pk).order_by('pk')


def provider(row,item,statement_at=None,*,posting=False):
    e,r,q,b=sponsor._bound(row,locked=posting)
    order=live._order(q,b)
    success=live._lookup('opay-sponsor-success:'+q.reference,live.SUCCESS)
    at=parse_datetime(item['paid_at'])
    if (order!=item['order'] or item['gross_total']!=q.amount_kobo or
            success!={**b,'order':order,'status':'SUCCESS','voided':False} or
            not at or at.utcoffset() is None or at<e.created_at.replace(microsecond=0) or
            (statement_at is not None and at>statement_at) or
            r.state not in ('verified','review') or (posting and r.state!='verified')):
        raise ValueError('Exact verified sponsorship order and settlement chronology required')
    if DomainEvent.objects.filter(key=f'opay-sponsor-credit:{row.pk}',kind=sponsor.CREDIT).exists():
        raise ValueError('Standalone sponsorship allocation reserved')
    return {'agreement':row.pk,'invoice':b['invoice'],'reference':q.reference,'order':order,
            'merchant':b['merchant'],'account':b['account'],'gross_total':item['gross_total'],
            'fee_total':item['fee_total'],'paid_at':item['paid_at']}


def receipt(row):
    e=DomainEvent.objects.get(key=f'opay-sponsor-grouped-receipt:{row.pk}',kind=RECEIPT)
    p=e.payload
    source_evidence(p['first_report'])
    if p!={**provider(row,p),'first_report':p['first_report']}:
        raise ValueError('Grouped sponsorship original order conflict')
    return p


def lines(gross,fee):
    return [('provider_clearing',gross-fee,0),('deferred_revenue',0,gross)]+(
        [('processing_expense',fee,0)] if fee else [])


def prepare(actor,line,item,report,bank):
    from .sponsor_invoice_r14 import gate, COLLECTION
    gate(actor)
    row=Agreement.objects.select_for_update().get(pk=item['agreement'])
    if (row.state!='draft' or row.movement_id or not row.sponsor.active or
            row.contract_evidence in (report,bank) or
            DomainEvent.objects.filter(kind=COLLECTION,payload__agreement=row.pk).exists()):
        raise ValueError('Unfunded OPay sponsorship installment required')
    renewal=DomainEvent.objects.filter(kind='finance.sponsor_renewal_draft',payload__agreement=row.pk).first()
    if renewal:
        prior=Agreement.objects.select_for_update().filter(pk=renewal.payload['previous'],sponsor_id=row.sponsor_id,university_id=row.university_id,state='active',ends_at__lte=timezone.now(),movement__isnull=False).first()
        if not prior:raise ValueError('Prior funded period must end before renewal')
        sponsor.require_delivery(prior)
    p=provider(row,item,line.occurred_at,posting=True)
    received=collected(row)
    previous=events(row).last()
    if previous:
        from cwic.models import BankMovement055m
        old=receipt(row)
        if old!={**p,'first_report':old['first_report']} or BankMovement055m.objects.get(pk=previous.payload['movement']).statement.occurred_at>line.occurred_at:
            raise ValueError('Original order or installment chronology changed')
    else:
        record_event(key=f'opay-sponsor-grouped-receipt:{row.pk}',kind=RECEIPT,payload={**p,'first_report':report})
    require_allocation(item,received,item['gross'],item['fee'])
    return {'agreement':row.pk,'invoice':p['invoice'],'provider_id':p['order'],
            'prior':received,'gross':item['gross'],'fee':item['fee']},p['merchant']


def post(actor,batch,movement,a):
    row=Agreement.objects.select_for_update().get(pk=a['agreement'])
    k=f'opay-sponsor-allocate:{row.pk}:{movement.statement_id}'
    j=post_journal(reference=k,occurred_at=movement.statement.occurred_at,
                   description='Reviewed OPay sponsorship allocation',lines=lines(a['gross'],a['fee']))
    e=record_event(key=k,kind=ALLOCATION,payload={**a,'batch':batch.pk,
        'movement':movement.pk,'journal':j.pk,'evidence':batch.payload['evidence'],'actor':str(actor.pk)})
    if a['prior']+a['gross']==contract_total(row.seat_count,row.unit_kobo):
        row.movement=movement;row.grouped_funding=True;row.state='active'
        row.starts_at=timezone.now();row.ends_at=monthly_end(row.starts_at)
        row.save(update_fields=['movement','grouped_funding','state','starts_at','ends_at'])
        record_event(key=f'sponsor:funded:{row.pk}',kind='finance.sponsor_funded',
                     payload={'agreement':row.pk,'movement':movement.pk,'actor':str(actor.pk)})
    return e


def validate(batch,movement,item,a,event):
    row=Agreement.objects.get(pk=a['agreement']);p=receipt(row)
    expected=provider(row,item,movement.statement.occurred_at)
    if p!={**expected,'first_report':p['first_report']} or a['invoice']!=p['invoice'] or a['provider_id']!=p['order']:
        raise ValueError('Sponsorship receipt identity conflict')
    from .campaign_settlement_r67 import BATCH
    first=DomainEvent.objects.get(kind=BATCH,payload__opay_report__digest=p['first_report'])
    if first.pk>batch.pk or not any(x.get('agreement')==row.pk and all(x[k]==p[k] for k in ('order','gross_total','fee_total','paid_at')) for x in first.payload['opay_report']['items']):
        raise ValueError('Missing original sponsorship provider report')
    prior=list(events(row).filter(pk__lt=event.pk)[:1001])
    if len(prior)>1000 or sum(x.payload['gross'] for x in prior)!=a['prior']:
        raise ValueError('Sponsorship allocation history conflict')
    from cwic.models import BankMovement055m
    if any(BankMovement055m.objects.get(pk=x.payload['movement']).statement.occurred_at>movement.statement.occurred_at for x in prior):
        raise ValueError('Sponsorship installment out of order')
    require_allocation(item,a['prior'],a['gross'],a['fee'])
    k=f'opay-sponsor-allocate:{row.pk}:{movement.statement_id}'
    if event.key!=k or event.payload!={**a,'batch':batch.pk,'movement':movement.pk,
        'journal':event.payload['journal'],'evidence':batch.payload['evidence'],'actor':batch.payload['actor']}:
        raise ValueError('Missing or altered sponsorship allocation')
    j=JournalEntry.objects.get(pk=event.payload['journal'])
    if j.reference!=k or j.occurred_at!=movement.statement.occurred_at or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(lines(a['gross'],a['fee'])):
        raise ValueError('Sponsorship allocation journal mismatch')
    if BankMovement055m.objects.filter(journal=j).exists():raise ValueError('Sponsorship allocation cannot create another bank movement')
    return p['merchant']


def collected(row):
    from .campaign_settlement_r67 import BATCH,validate_batch
    total=0;ev=list(events(row)[:1001]);actual=set()
    if len(ev)>1000:raise ValueError('Sponsorship installment bound exceeded')
    for e in ev:
        batch=DomainEvent.objects.get(kind=BATCH,pk=e.payload['batch']);m=validate_batch(batch)
        if e.payload['movement']!=m.pk or e.payload['prior']!=total or m.pk in actual:
            raise ValueError('Sponsorship collected history mismatch')
        actual.add(m.pk);total+=e.payload['gross']
    if row.grouped_funding:
        if not ev or total!=contract_total(row.seat_count,row.unit_kobo) or row.movement_id!=ev[-1].payload['movement']:
            raise ValueError('Incomplete grouped sponsorship activation evidence')
        funded=DomainEvent.objects.get(kind='finance.sponsor_funded',key=f'sponsor:funded:{row.pk}')
        if funded.payload.get('agreement')!=row.pk or funded.payload.get('movement')!=row.movement_id:
            raise ValueError('Grouped sponsorship funding event mismatch')
    elif row.movement_id and ev or ev and total>=contract_total(row.seat_count,row.unit_kobo):
        raise ValueError('Mixed legacy or incomplete grouped sponsorship projection')
    if total>contract_total(row.seat_count,row.unit_kobo):raise ValueError('Overfunded sponsorship')
    orphan=set(JournalEntry.objects.filter(reference__startswith=f'opay-sponsor-allocate:{row.pk}:').values_list('reference',flat=True))
    if orphan!={e.key for e in ev}:raise ValueError('Orphan sponsorship allocation journal')
    return total
