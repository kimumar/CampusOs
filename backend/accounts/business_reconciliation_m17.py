"""Read-only financial evidence inspection. Never accrues, reserves or pays money.
Original NGN settlement/bank identity is revalidated; historical reward checks may
allow recorded post-settlement payment/order refunds, which M14 reverses separately.
No present-day membership is inferred as historical campus attribution.
"""
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from cwic.models import BankSettlement, BankStatementLine, PaymentReversal055k, SettlementReversal055m
from .models import CommerceReceiptM01, GoogleSettlementAllocationM01, CampusBusinessSettings
from .settlement_evidence_m01 import google_bank_matches, paystack_bank_matches
from .business_m09 import owner, current
from .business_rules_m09 import campus
from .business_reconciliation_rules_m17 import allocate_net, compare_prices


def inspect_paystack(pk,allow_payment_refunds=False):
    s=BankSettlement.objects.get(pk=pk)
    members=list(s.payments.select_related('payment__user').order_by('payment_id')[:501])
    if not 1<=len(members)<=500: raise ValueError('Settlement outside bounded review scope')
    pids=[m.payment_id for m in members]
    from .mixed_paystack_r72 import bank_evidence
    line,bank_credit=bank_evidence(s);now=timezone.now()
    if s.deduction_kobo or SettlementReversal055m.objects.filter(settlement=s).exists() or (not allow_payment_refunds and PaymentReversal055k.objects.filter(payment_id__in=pids).exists()):raise ValueError('Settlement deduction/reversal requires specialist review')
    receipts={r.payment_id:r for r in CommerceReceiptM01.objects.filter(payment_id__in=pids)}
    gross=sum(m.payment.amount_ngn*100 for m in members)
    for m in members:
        p=m.payment;r=receipts.get(p.pk)
        if not r or r.sandbox or r.provider!='paystack' or r.user_id!=p.user_id or r.amount_kobo!=p.amount_ngn*100 or not p.verified or p.plan!='monthly':raise ValueError('Nonqualifying receipt in settlement')
        if not paystack_bank_matches(gross=s.gross_kobo,fee=s.fee_kobo,net=s.net_kobo,deduction=s.deduction_kobo,allocated_gross=gross,allocated_deduction=0,bank_credit=bank_credit,payment_gross=r.amount_kobo,payment_verified_at=p.verified_at,settled_at=s.settled_at,bank_at=line.occurred_at,now=now,reference_matches=line.bank_reference==s.bank_reference):raise ValueError('Bank evidence mismatch')
    basis='exact_single_or_zero_fee' if len(members)==1 or s.fee_kobo==0 else 'proportional_estimate_not_provider_itemisation'
    parts=allocate_net([(m.payment_id,m.payment.amount_ngn*100) for m in members],s.net_kobo)
    if len(members)>1 and s.fee_kobo:
        from .paystack_fee_evidence_r37 import itemised_parts
        try:parts=itemised_parts(s,members);basis='exact_provider_itemisation'
        except ValueError:pass # Display estimate only; capture rejects this basis.
    return {'provider':'paystack','settlement':pk,'gross_kobo':gross,'net_kobo':s.net_kobo,'allocation_basis':basis,'payments':[{'id':i,'net_kobo':n} for i,n in parts.items()]}


def inspect_google(pk,allow_order_refunds=False,reporting_refunds=False):
    rows=list(GoogleSettlementAllocationM01.objects.filter(movement_id=pk).select_related('order__purchase__receipt','movement__statement').order_by('order_id')[:501])
    if not 1<=len(rows)<=500:raise ValueError('Allocation outside bounded review scope')
    movement=rows[0].movement;line=movement.statement;now=timezone.now()
    if movement.kind!='google_settlement_m01':raise ValueError('Wrong bank movement kind')
    total=sum(r.net_kobo for r in rows)
    from .google_netted_settlement_r45 import validated_deduction
    deduction=validated_deduction(movement,rows)
    for a in rows:
        o=a.order;r=o.purchase.receipt
        allowed_states=('PROCESSED','PARTIALLY_REFUNDED','REFUNDED') if allow_order_refunds else ('PROCESSED',)
        if r.sandbox or r.provider!='google' or o.state not in allowed_states or (not allow_order_refunds and o.refund_kobo) or o.refund_kobo<0 or o.refund_kobo>o.amount_kobo or o.tax_kobo or a.gross_kobo!=o.amount_kobo:raise ValueError('Complex or nonqualifying order needs review')
        from .google_promotion_r45 import verify_discount
        verify_discount(o,a)
        normal=a.net_kobo==o.developer_net_kobo and google_bank_matches(bank_credit=line.signed_kobo+deduction,allocated_net=total,allocation_net=a.net_kobo,gross=a.gross_kobo,event_at=o.event_at,bank_at=line.occurred_at,now=now)
        if o.refund_kobo:
            from .google_refund_evidence_r36 import verified_refund_allocation
            if not (allow_order_refunds and reporting_refunds and o.state in ('REFUNDED','PARTIALLY_REFUNDED') and line.occurred_at<=now and verified_refund_allocation(o,a)):raise ValueError('Verified final refund evidence required')
        elif not normal:raise ValueError('Bank evidence mismatch')
    return {'provider':'google','settlement':pk,'gross_kobo':sum(a.gross_kobo for a in rows),'net_kobo':total,'allocation_basis':'recorded_provider_net','bank_credit_kobo':line.signed_kobo,'refund_deduction_kobo':deduction,'payments':[{'id':a.order_id,'net_kobo':a.net_kobo} for a in rows]}


@transaction.atomic
def review_settlement(actor,provider,pk):
    owner(actor)
    if type(pk) is not int or pk<=0:raise ValueError('Settlement ID required')
    if provider=='paystack': report=inspect_paystack(pk)
    elif provider=='opay':
        from .opay_subscription_bank_m51a import inspect_reward_credit
        report=inspect_reward_credit(pk)
    elif provider=='google':report=inspect_google(pk)
    else:raise ValueError('Unknown provider')
    version,p=current()
    return {**report,'planning_policy_id':version.pk if version else None,'illustrative_campus_pool_kobo':campus(p,report['net_kobo'])['pool_kobo'],'historical_campus_attribution_verified':False,'payable':False,'warning':'Read-only current-policy sensitivity; not a historical entitlement. No campus attribution or payout.'}


def pricing_comparison(actor):
    owner(actor)
    # Do not instantiate settings in a read-only inspection.
    row=CampusBusinessSettings.objects.filter(pk=1).first()
    version,p=current()
    return {**compare_prices(p, row.monthly_intro_price_ngn*100 if row else p['intro_price_kobo'],row.monthly_price_ngn*100 if row else p['monthly_price_kobo'],row.monthly_sales_enabled if row else False),'planning_policy_id':version.pk if version else None,'provider_verified':False,'publish_allowed':False}
