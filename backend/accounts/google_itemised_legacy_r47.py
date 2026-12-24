"""Bridge a verified original legacy allocation, without reposting its cash.
Previously posted principal reversals require exact matched bank evidence.
"""
from cwic.models import DomainEvent,JournalEntry
from cwic.finance055k import source_evidence
from .models import GoogleSettlementAllocationM01
from .google_netted_settlement_r45 import verify_posting
from .google_refund_accounting_r37 import _original_earned,_prior
from .financial_evidence_rules_r37 import exact_journal
from .google_itemised_rules_r46 import snapshot


def baseline(order):
    a=GoogleSettlementAllocationM01.objects.select_related('movement__statement','movement__journal').filter(order=order).first()
    if not a:return None,0,None,None
    if order.purchase.receipt.sandbox or a.gross_kobo!=order.amount_kobo or order.tax_kobo:raise ValueError('Legacy original order identity conflict')
    bank=a.movement.statement.occurred_at
    source_evidence(a.movement.evidence_sha256)
    verify_posting(a.movement,list(GoogleSettlementAllocationM01.objects.filter(movement=a.movement).order_by('order_id')))
    j=JournalEntry.objects.get(reference=f'google-order:{order.pk}',occurred_at=bank)
    exact_journal(j.lines.values_list('account','debit_kobo','credit_kobo'),[('provider_clearing',a.gross_kobo,0),('deferred_revenue',0,a.gross_kobo)])
    refunded,reversed_earned=_prior(order,a)
    from .google_tax_evidence_r45 import KIND
    from .policy_runtime_m09 import digest
    sources=[e for e in DomainEvent.objects.filter(kind=KIND,payload__order=order.pk,payload__state='PROCESSED') if e.payload['customer_total_kobo']==a.gross_kobo and e.payload['customer_tax_kobo']==0 and e.payload['customer_refund_kobo']==0 and e.payload['developer_net_kobo']==a.net_kobo and e.key=='google-tax-evidence:'+digest(e.payload)]
    if not sources:raise ValueError('Original zero-tax provider snapshot missing')
    from django.utils.dateparse import parse_datetime
    times=[parse_datetime(e.payload['event_at']) for e in sources];times=[t for t in times if t is not None and t<=bank]
    if not times:raise ValueError('Original provider chronology missing')
    from .google_promotion_r45 import funded_for,_discount_posted
    quote=funded_for(order)
    if quote:
        _discount_posted(order,quote,a)
        if refunded:raise ValueError('Previously reversed legacy promotional discount requires migration review')
    from django.db.models import Q,Max
    earned=JournalEntry.objects.filter(Q(reference__startswith=f'google-earned:{order.pk}:')|Q(reference=f'google-earned-final:{order.pk}'))
    last=max(bank,earned.aggregate(v=Max('occurred_at'))['v'] or bank)
    if refunded:
        from .google_refund_accounting_r37 import KIND as REFUND_KIND
        from .google_netted_settlement_r45 import ITEM_KIND
        from cwic.models import BankMovement055m
        for event in DomainEvent.objects.filter(kind=REFUND_KIND,payload__order=order.pk).order_by('pk'):
            item=DomainEvent.objects.get(key=f'm14-google-refund-bank-item:{event.pk}',kind=ITEM_KIND)
            movement=BankMovement055m.objects.select_related('statement','journal').get(pk=item.payload['movement'])
            if item.payload!={'event':event.pk,'movement':movement.pk}:raise ValueError('Legacy refund match identity conflict')
            source_evidence(movement.evidence_sha256)
            if movement.kind=='google_settlement_m01':
                verify_posting(movement,list(GoogleSettlementAllocationM01.objects.filter(movement=movement).order_by('order_id')))
            elif movement.kind=='google_refund_principal_r37':
                match=DomainEvent.objects.get(key=f'm14-google-refund-bank:{movement.statement_id}',kind='finance.google_refund_bank_r37')
                ids=match.payload['events'];entries=list(DomainEvent.objects.filter(pk__in=ids,kind=REFUND_KIND))
                if event.pk not in ids or len(entries)!=len(ids) or sum(x.payload['cumulative_kobo']-x.payload['prior_kobo'] for x in entries)!=-movement.statement.signed_kobo or match.payload!={'statement':movement.statement_id,'events':sorted(ids),'amount_kobo':-movement.statement.signed_kobo,'evidence':movement.evidence_sha256,'movement':movement.pk}:raise ValueError('Legacy refund bank totals conflict')
                for entry in entries:
                    if not DomainEvent.objects.filter(key=f'm14-google-refund-bank-item:{entry.pk}',kind=ITEM_KIND,payload={'event':entry.pk,'movement':movement.pk}).exists():raise ValueError('Legacy refund bank item missing')
                if movement.journal.reference!=f'google-refund-bank:{movement.statement_id}' or movement.journal.occurred_at!=movement.statement.occurred_at:raise ValueError('Legacy refund bank journal identity conflict')
                amount=-movement.statement.signed_kobo
                exact_journal(movement.journal.lines.values_list('account','debit_kobo','credit_kobo'),[('provider_clearing',amount,0),('bank',0,amount)])
            else:raise ValueError('Unknown legacy refund match')
            event_at=parse_datetime(event.payload['provider_event_at'])
            if event_at is None or not bank<=event_at<=movement.statement.occurred_at:raise ValueError('Legacy refund chronology conflict')
            if not DomainEvent.objects.filter(kind='business.google_verified_refund_r36',payload__order=order.pk,payload__allocation=a.pk,payload__provider_event_at=event.payload['provider_event_at'],payload__provider_refund_kobo=event.payload['cumulative_kobo'],payload__provider_tax_kobo=0).exists():raise ValueError('Legacy refund provider evidence missing')
            times.append(event_at)
            last=max(last,movement.statement.occurred_at,JournalEntry.objects.get(pk=event.payload['journal']).occurred_at)
        last=max(last,JournalEntry.objects.filter(reference__startswith=f'google-retained-earned:{order.pk}:').aggregate(v=Max('occurred_at'))['v'] or last)
    recognized=_original_earned(order)-reversed_earned
    if not 0<=recognized<=a.gross_kobo-refunded:raise ValueError('Legacy earned amount conflict')
    return snapshot(dict(gross_kobo=a.gross_kobo,tax_kobo=0,fee_kobo=a.gross_kobo-a.net_kobo,refund_kobo=refunded,refund_tax_kobo=0,fee_credit_kobo=0,net_kobo=a.net_kobo-refunded)),recognized,last,max(times)
