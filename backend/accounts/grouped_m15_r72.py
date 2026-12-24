"""Exact M15 clearing allocations inside the established commercial bank batch.
The parent owns the only bank journal. Each agreement has one independently
verified receipt allocation and its own deferred revenue / fee journal.
"""
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, JournalEntry
from cwic.services import post_journal, record_event
from .models import CommercialAgreementM15
from .campaign_checkout_r66 import billing, settlement_data
from .commercial_advance_r66 import ADVANCE, advance_rows, state
from .campaign_settlement_rules_r67 import allocation
from .ambassador_prize_rules_r68 import advance_lines


def clearing_lines(gross,fee):
    return [('provider_clearing' if account=='bank' else account,d,c) for account,d,c in advance_lines(gross,fee)]


def plan_allocation(identity,gross,line,provider_batch_id,*,grouped_opay=False):
    c,invoice=billing(identity)
    if invoice.payload.get('route')!='m15' or c.payload['state'] not in ('approved','paused','closed'):raise ValueError('Approved M15 campaign required')
    agreement=CommercialAgreementM15.objects.select_for_update().get(pk=invoice.pk)
    current=state(agreement);receipt=settlement_data(invoice,grouped_opay=grouped_opay)
    if current['returned'] or (not current['count'] and agreement.settlements.exists()) or current['received']+gross>agreement.amount_kobo or line.occurred_at<agreement.signed_at or line.occurred_at<parse_datetime(receipt['paid_at']):raise ValueError('Invalid advance collection history')
    rows=advance_rows(agreement)
    if rows.exclude(payload__provider_reference=receipt['reference']).exists():raise ValueError('Mixed provider and independent advance credits')
    previous=rows.last()
    if previous:
        from cwic.models import BankMovement055m
        from .m15_receipt_r87 import receipt_context
        if receipt_context(previous).occurred_at>line.occurred_at:raise ValueError('Provider allocation predates previous credit')
    if provider_batch_id is not None and (current['received'] or gross!=receipt['gross_kobo']):raise ValueError('Provider batch requires whole unallocated receipt')
    fee=allocation(receipt['gross_kobo'],receipt['fee_kobo'],current['received'],gross)
    return {'route':'m15','campaign':identity,'invoice':agreement.pk,'provider_id':receipt['provider_id'],'prior':current['received'],'gross':gross,'fee':fee},receipt


def post_allocation(actor,batch,movement,a):
    _,invoice=billing(a['campaign']);receipt=settlement_data(invoice,grouped_opay=bool(batch.payload.get('opay_report')))
    key=f'r66-advance:{a["invoice"]}:{movement.statement_id}'
    j=post_journal(reference=key,occurred_at=movement.statement.occurred_at,description='Exact grouped M15 provider allocation',lines=clearing_lines(a['gross'],a['fee']))
    return record_event(key=key,kind=ADVANCE,payload={'agreement':a['invoice'],'campaign':a['campaign'],'statement':movement.statement_id,'movement':movement.pk,'amount_kobo':a['gross'],'evidence':batch.payload['evidence'],'actor':str(actor.pk),'provider_fee':a['fee'],'provider_reference':receipt['reference'],'provider_prior':a['prior'],'batch':batch.pk,'allocation_journal':j.pk})


def validate_allocation(batch,m,a,advances):
    """No recursive call to state(): used inside both direct and M15 reconciliation."""
    c,invoice=billing(a['campaign']);v=settlement_data(invoice,grouped_opay=bool(batch.payload.get('opay_report')))
    if invoice.payload.get('route')!='m15' or invoice.pk!=a['invoice'] or v['provider_id']!=a['provider_id']:raise ValueError('M15 provider binding mismatch')
    matching=[e for e in advances if e.payload.get('agreement')==invoice.pk]
    if len(matching)!=1:raise ValueError('Missing or duplicate M15 batch allocation')
    e=matching[0];p=e.payload;n=a['gross'];fee=a['fee'];key=f'r66-advance:{invoice.pk}:{m.statement_id}'
    expected={'agreement':invoice.pk,'campaign':a['campaign'],'statement':m.statement_id,'movement':m.pk,'amount_kobo':n,'evidence':batch.payload['evidence'],'provider_fee':fee,'provider_reference':v['reference'],'provider_prior':a['prior'],'batch':batch.pk}
    if e.key!=key or any(p.get(k)!=val for k,val in expected.items()):raise ValueError('M15 allocation identity mismatch')
    previous=DomainEvent.objects.filter(kind=ADVANCE,payload__agreement=invoice.pk,pk__lt=e.pk)
    if previous.exclude(payload__provider_reference=v['reference']).exists() or sum(x.payload['amount_kobo'] for x in previous)!=a['prior'] or allocation(v['gross_kobo'],v['fee_kobo'],a['prior'],n)!=fee or parse_datetime(v['paid_at'])>m.statement.occurred_at:raise ValueError('M15 allocation history mismatch')
    j=JournalEntry.objects.get(pk=p['allocation_journal'])
    if j.reference!=key or j.occurred_at!=m.statement.occurred_at or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(clearing_lines(n,fee)):raise ValueError('M15 clearing journal mismatch')
    return e


def reconcile_campaign(identity):
    c,invoice=billing(identity)
    if invoice.payload.get('route')=='m15':return state(CommercialAgreementM15.objects.get(pk=invoice.pk))
    from .campaign_finance_r65 import reconcile
    return reconcile(invoice)


def post_zero_allocation(actor,batch,a):
    from .m15_receipt_r87 import zero_key
    _,invoice=billing(a['campaign']);v=settlement_data(invoice)
    key=zero_key(a['invoice'],batch.pk);at=parse_datetime(batch.payload['occurred_at'])
    j=post_journal(reference=key,occurred_at=at,description='Reviewed M15 non-bank provider allocation',lines=clearing_lines(a['gross'],a['fee']))
    return record_event(key=key,kind=ADVANCE,payload={'agreement':a['invoice'],'campaign':a['campaign'],'statement':None,'movement':None,'zero_batch':batch.pk,'receipt_at':batch.payload['occurred_at'],'amount_kobo':a['gross'],'evidence':batch.payload['evidence'],'actor':str(actor.pk),'provider_fee':a['fee'],'provider_reference':v['reference'],'provider_prior':a['prior'],'batch':batch.pk,'allocation_journal':j.pk})


def validate_zero_allocation(batch,a):
    from .m15_receipt_r87 import receipt_context
    c,invoice=billing(a['campaign']);v=settlement_data(invoice)
    if invoice.payload.get('route')!='m15' or invoice.pk!=a['invoice'] or v['provider_id']!=a['provider_id'] or a['prior']!=0 or a['gross']!=v['gross_kobo'] or allocation(v['gross_kobo'],v['fee_kobo'],0,a['gross'])!=a['fee']:raise ValueError('Invalid zero M15 receipt allocation')
    e=DomainEvent.objects.get(kind=ADVANCE,payload__batch=batch.pk,payload__agreement=invoice.pk)
    expected={'agreement':invoice.pk,'campaign':a['campaign'],'statement':None,'movement':None,'zero_batch':batch.pk,'receipt_at':batch.payload['occurred_at'],'amount_kobo':a['gross'],'evidence':batch.payload['evidence'],'provider_fee':a['fee'],'provider_reference':v['reference'],'provider_prior':0,'batch':batch.pk}
    if any(e.payload.get(k)!=value for k,value in expected.items()) or DomainEvent.objects.filter(kind=ADVANCE,payload__agreement=invoice.pk,pk__lt=e.pk).exists():raise ValueError('Zero M15 allocation identity/history mismatch')
    if receipt_context(e).occurred_at<max(CommercialAgreementM15.objects.get(pk=invoice.pk).signed_at,parse_datetime(v['paid_at'])):raise ValueError('Zero receipt predates collection')
    return e,v
