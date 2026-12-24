"""Bounded, authoritative final reversal verification shared by rewards and promotions."""
from cwic.models import PaymentReversal055k
from cwic.finance055k import verify_reversal_source


def verified_total(payment):
    gross=payment.amount_ngn*100
    total=0
    rows=list(PaymentReversal055k.objects.filter(payment=payment).order_by('pk')[:501])
    if len(rows)>500:raise ValueError('Refund history exceeds safe review capacity')
    for row in rows:
        total+=verify_reversal_source(row,payment)
        if total>gross:raise ValueError('Refund exceeds original payment')
    return total
