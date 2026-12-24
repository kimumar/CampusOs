"""One real mixed bank credit, exact subscription fee allocation, no synthetic statement.
Subscription BankSettlement is an allocation backed by the parent bank movement;
existing subscription receipt and fee-evidence semantics are preserved.
"""
from django.db.models import Q
from cwic.models import BankSettlement,BankSettlementPayment,BankStatementLine,DomainEvent,JournalEntry,PaymentReversal055k,BankMovement055m
from cwic.services import post_journal,record_event
from .models import SubscriptionPayment
from .payment_guard034 import REFERENCE
from .paystack_fee_evidence_r37 import identity,itemised_parts,KIND
from .financial_evidence_rules_r37 import provider_fee


def receipt_journal(payment,amount,at):
    j=JournalEntry.objects.get(reference=f'receipt:{payment.pk}')
    if not payment.verified_at or payment.verified_at>at or j.occurred_at>at or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted([('provider_clearing',amount,0),('deferred_revenue',0,amount)]):raise ValueError('Exact subscription receipt journal required')


def plan_subscriptions(snapshot,commercial,line,*,nonbank=False):
    from .paystack_service import verify
    remaining={k:v for k,v in snapshot['transactions'].items() if k not in {r['reference'] for r in commercial}}
    if not remaining or len(remaining)>99 or not all(REFERENCE.fullmatch(ref) for ref in remaining):raise ValueError('Mixed provider batch requires exact subscription references')
    if not nonbank and BankSettlement.objects.filter(bank_reference=line.bank_reference).exists():raise ValueError('Bank reference already used by subscription settlement')
    out=[]
    for ref,gross in sorted(remaining.items()):
        p=SubscriptionPayment.objects.select_for_update().get(external_reference=ref,verified=True)
        if p.amount_ngn*100!=gross or BankSettlementPayment.objects.filter(payment=p).exists() or (not nonbank and PaymentReversal055k.objects.filter(payment=p).exists()):raise ValueError('Subscription is not an unallocated verified receipt')
        from .models import CommerceReceiptM01
        if not CommerceReceiptM01.objects.filter(payment=p,provider='paystack',sandbox=False,user_id=p.user_id,reference=ref,amount_kobo=gross).exists() or p.plan!='monthly':raise ValueError('Exact live monthly subscription receipt required')
        receipt_journal(p,gross,line.occurred_at)
        fee=provider_fee(verify(ref),ref,gross)
        out.append({'payment':p.pk,'reference':ref,'gross_kobo':gross,'fee_kobo':fee})
    return out


def fee_lines(fee):
    return [('processing_expense',fee,0),('provider_clearing',0,fee)] if fee else []


def post_subscriptions(actor,movement,digest,batch_id,rows):
    gross=sum(x['gross_kobo'] for x in rows);fee=sum(x['fee_kobo'] for x in rows)
    s=BankSettlement.objects.create(reference=f'r72-mixed-paystack:{batch_id}',bank_reference=movement.statement.bank_reference,settled_at=movement.statement.occurred_at,gross_kobo=gross,fee_kobo=fee,net_kobo=gross-fee,evidence_sha256=digest,recorded_by=actor,commercial_batch_movement=movement)
    for x in rows:
        m=BankSettlementPayment.objects.create(settlement=s,payment_id=x['payment']);data=identity(m)
        if (data['gross_kobo'],data['reference'])!=(x['gross_kobo'],x['reference']):raise ValueError('Subscription changed during batch allocation')
        record_event(key=f'm13-paystack-fee:{m.pk}',kind=KIND,payload={**data,'fee_kobo':x['fee_kobo']})
    if fee:post_journal(reference=f'bank-settlement:{s.pk}',occurred_at=s.settled_at,description='Verified fees on mixed subscription portion; bank in parent batch',lines=fee_lines(fee))
    return s


def validate_subscription(batch,movement):
    ident=batch.payload.get('subscription_settlement');qs=BankSettlement.objects.filter(commercial_batch_movement=movement)
    if ident is None:
        if qs.exists():raise ValueError('Unbound subscription allocation')
        return []
    if not batch.payload.get('provider_batch'):raise ValueError('Mixed allocation requires independently verified batch')
    s=qs.get(pk=ident);line=movement.statement
    if s.reference!=f'r72-mixed-paystack:{batch.payload["provider_batch"]["id"]}' or s.bank_reference!=line.bank_reference or s.settled_at!=line.occurred_at or s.evidence_sha256!=batch.payload['evidence'] or s.deduction_kobo or s.deductions055m.exists() or BankStatementLine.objects.filter(settlement=s).exists():raise ValueError('Mixed subscription bank binding mismatch')
    members=list(s.payments.select_related('payment').order_by('pk')[:101]);parts=itemised_parts(s,members)
    out=[]
    for m in members:
        data=identity(m);n=data['gross_kobo'];receipt_journal(m.payment,n,line.occurred_at)
        out.append({'reference':data['reference'],'gross_kobo':n,'fee_kobo':n-parts[m.payment_id]})
    j=JournalEntry.objects.filter(reference=f'bank-settlement:{s.pk}').first()
    if s.fee_kobo:
        if not j or j.occurred_at!=s.settled_at or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(fee_lines(s.fee_kobo)):raise ValueError('Mixed subscription fee journal mismatch')
    elif j:raise ValueError('Unexpected zero-fee journal')
    return out


def bank_evidence(settlement):
    """Actual statement plus independently validated amount for this subscription portion."""
    if settlement.provider_clearing_batch_id:
        raise ValueError("Provider offset is not independently matched bank cash")
    if not settlement.commercial_batch_movement_id:
        lines=list(BankStatementLine.objects.filter(settlement=settlement)[:2])
        if len(lines)!=1:raise ValueError('Exactly one bank credit required')
        return lines[0],lines[0].signed_kobo
    from .campaign_settlement_r67 import BATCH,validate_batch
    b=DomainEvent.objects.get(kind=BATCH,payload__subscription_settlement=settlement.pk)
    m=validate_batch(b)
    if m.pk!=settlement.commercial_batch_movement_id:raise ValueError('Mixed bank movement conflict')
    return m.statement,settlement.net_kobo


def post_zero_subscriptions(actor,batch,rows,at):
    if not rows or batch.payload.get('zero_clearing') is not True:raise ValueError('Exact non-bank batch required')
    gross=sum(x['gross_kobo'] for x in rows);fee=sum(x['fee_kobo'] for x in rows)
    s=BankSettlement.objects.create(reference=f'r78-zero-paystack:{batch.payload["provider_batch"]["id"]}',bank_reference=None,settled_at=at,gross_kobo=gross,fee_kobo=fee,net_kobo=gross-fee,evidence_sha256=batch.payload['evidence'],recorded_by=actor,provider_clearing_batch=batch)
    for x in rows:
        m=BankSettlementPayment.objects.create(settlement=s,payment_id=x['payment']);data=identity(m)
        if (data['gross_kobo'],data['reference'])!=(x['gross_kobo'],x['reference']):raise ValueError('Subscription changed during clearing')
        record_event(key=f'm13-paystack-fee:{m.pk}',kind=KIND,payload={**data,'fee_kobo':x['fee_kobo']})
    if fee:post_journal(reference=f'bank-settlement:{s.pk}',occurred_at=at,description='Verified subscription fees in non-bank provider offset',lines=fee_lines(fee))
    return s

def validate_zero_subscriptions(batch,at):
    expected=batch.payload.get('zero_subscription_receipts',[]);qs=BankSettlement.objects.filter(provider_clearing_batch=batch)
    if not expected:
        if qs.exists():raise ValueError('Unbound non-bank subscription allocation')
        return []
    s=qs.get()
    if s.reference!=f'r78-zero-paystack:{batch.payload["provider_batch"]["id"]}' or s.bank_reference is not None or s.commercial_batch_movement_id or s.settled_at!=at or s.evidence_sha256!=batch.payload['evidence'] or s.deduction_kobo or s.deductions055m.exists() or BankStatementLine.objects.filter(settlement=s).exists():raise ValueError('Non-bank subscription source mismatch')
    members=list(s.payments.select_related('payment').order_by('pk')[:101]);parts=itemised_parts(s,members);actual=[]
    for m in members:
        data=identity(m);n=data['gross_kobo'];receipt_journal(m.payment,n,at)
        actual.append({'payment':m.payment_id,'reference':data['reference'],'gross_kobo':n,'fee_kobo':n-parts[m.payment_id]})
    if sorted(actual,key=lambda x:x['reference'])!=sorted(expected,key=lambda x:x['reference']):raise ValueError('Non-bank subscription membership mismatch')
    j=JournalEntry.objects.filter(reference=f'bank-settlement:{s.pk}').first()
    if s.fee_kobo:
        if not j or j.occurred_at!=at or BankMovement055m.objects.filter(journal=j).exists() or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(fee_lines(s.fee_kobo)):raise ValueError('Non-bank fee journal mismatch')
    elif j:raise ValueError('Unexpected zero-fee journal')
    return actual
