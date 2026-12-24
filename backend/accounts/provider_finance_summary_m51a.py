"""Read-only dual-gateway financial monitoring using recorded evidence.
Amounts are database facts, not bank proof, revenue recognition or release authority.
No provider requests or new journal writer. Mixed and netted settlements are excluded
from the standalone totals; they remain in the original reconciliation workspace.
"""


def subscription_summary():
    from django.db.models import Count, Sum, Q, F, Exists, OuterRef
    from .models import CommerceReceiptM01
    from cwic.models import BankSettlement, BankSettlementPayment, BankStatementLine
    result=[]
    for provider in ('paystack','opay'):
        # Only actual live verified subscription rows with matching receipt fields.
        receipts=CommerceReceiptM01.objects.filter(provider=provider,sandbox=False,payment__isnull=False,
            payment__verified=True,payment__verified_at__isnull=False,
            user_id=F('payment__user_id'),reference=F('payment__external_reference'),amount_kobo=F('payment__amount_ngn')*100)
        if provider=='opay':receipts=receipts.filter(reference__startswith='opay_')
        else:receipts=receipts.exclude(reference__startswith='opay_')
        bound=BankSettlementPayment.objects.filter(payment_id=OuterRef('payment_id'))
        counts=receipts.annotate(bank_binding_exists=Exists(bound)).aggregate(
            verified=Count('pk'),allocated=Count('pk',filter=Q(bank_binding_exists=True)),
            unallocated_kobo=Sum('amount_kobo',filter=Q(bank_binding_exists=False)),
            review=Count('pk',filter=~Q(state='verified')))
        # A settlement is counted once, regardless of number of member payments.
        # Every member must have an exact, non-sandbox receipt for this provider.
        member=BankSettlementPayment.objects.filter(settlement_id=OuterRef('pk'))
        good_receipt=receipts.filter(payment_id=OuterRef('payment_id'))
        bad_member=member.annotate(matched=Exists(good_receipt)).filter(matched=False)
        bank=BankStatementLine.objects.filter(settlement_id=OuterRef('pk'),bank_reference=OuterRef('bank_reference'),
            signed_kobo=OuterRef('net_kobo'),occurred_at=OuterRef('settled_at'),signed_kobo__gt=0)
        standalone=BankSettlement.objects.filter(commercial_batch_movement__isnull=True,provider_clearing_batch__isnull=True,deduction_kobo=0,
            net_kobo__gt=0,gross_kobo=F('fee_kobo')+F('net_kobo')).filter(Exists(member),~Exists(bad_member),Exists(bank))
        standalone=standalone.annotate(members=Count('payments'),member_gross=Sum('payments__payment__amount_ngn')*100).filter(member_gross=F('gross_kobo'))
        # OPay currently supports only a standalone single-payment credit.
        if provider=='opay':standalone=standalone.filter(members=1)
        totals=standalone.aggregate(settlements=Count('pk'),gross_kobo=Sum('gross_kobo'),fee_kobo=Sum('fee_kobo'),net_kobo=Sum('net_kobo'))
        result.append({'provider':provider,'verified':counts['verified'],'allocated':counts['allocated'],
            'unallocated':counts['verified']-counts['allocated'],'unallocated_kobo':counts['unallocated_kobo'] or 0,
            'review':counts['review'],**{k:v or 0 for k,v in totals.items()}})
    return result
