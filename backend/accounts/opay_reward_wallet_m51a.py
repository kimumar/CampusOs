"""Read-only OPay personal commission eligibility through existing exact bank proof.
No new ledger, payment or release authority. All merchant and payout gates remain.
"""
from datetime import datetime
from .payout_destination_m01 import remaining_commission
from .payment_guard034 import OPAY_REFERENCE


def verified_wallet_part(row, settlement, line, report, refunded, now):
    """Bind the existing inspected bank credit to this exact commission and date."""
    receipt=row.receipt; payment=receipt.payment
    if (receipt.sandbox or receipt.provider!='opay' or receipt.state!='verified'
            or payment is None or not payment.verified or payment.plan!='monthly'
            or receipt.payment_id!=payment.pk or receipt.user_id!=payment.user_id
            or row.referrer_id==receipt.user_id or receipt.reference!=payment.external_reference
            or not isinstance(receipt.reference,str) or not OPAY_REFERENCE.fullmatch(receipt.reference) or receipt.amount_kobo!=payment.amount_ngn*100):
        raise ValueError('Exact live OPay commission receipt required')
    dates=(payment.verified_at,row.created_at,settlement.settled_at,line.occurred_at,now)
    if any(not isinstance(d,datetime) or d.utcoffset() is None for d in dates):
        raise ValueError('Aware commission and bank dates required')
    if not payment.verified_at<=row.created_at<=settlement.settled_at==line.occurred_at<=now:
        raise ValueError('Commission bank chronology conflict')
    gross=receipt.amount_kobo; net=settlement.net_kobo; fee=settlement.fee_kobo
    if (any(type(n) is not int for n in (gross,net,fee,refunded,row.amount_kobo))
            or not 0<row.amount_kobo<=gross or not 0<=refunded<=gross
            or not 0<net<=gross or fee!=gross-net or settlement.gross_kobo!=gross
            or settlement.deduction_kobo!=0 or line.signed_kobo!=net
            or line.settlement_id!=settlement.pk or line.bank_reference!=settlement.bank_reference
            or report!={'provider':'opay','settlement':settlement.pk,'gross_kobo':gross,'net_kobo':net,
                         'allocation_basis':'exact_provider_itemisation','payments':[{'id':payment.pk,'net_kobo':net}]}):
        raise ValueError('OPay commission bank identity conflict')
    return remaining_commission(row.amount_kobo,gross,refunded)


def inspect_wallet_part(row, settlement, now):
    """The real inspector enforces the hard merchant gate and exact evidence.
    Caller must separately validate the frozen commission policy; this is not a
    substitute for ledger activation or manual payout authorization.
    """
    from cwic.models import BankStatementLine
    from .opay_subscription_bank_m51a import inspect_reward_credit
    from .paystack_refund_evidence_r37 import verified_total
    report=inspect_reward_credit(settlement.pk,allow_payment_refunds=True)
    line=BankStatementLine.objects.get(settlement=settlement)
    refunded=verified_total(row.receipt.payment)
    return verified_wallet_part(row,settlement,line,report,refunded,now),line.occurred_at
