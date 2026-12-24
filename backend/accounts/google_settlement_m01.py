"""Restricted evidence-reviewed NGN settlement path; never infer FX or a fee.
Only ordinary, unrefunded, zero-tax orders with exact provider net amounts.
Nonstandard settlements remain in review rather than generating cash earnings.
"""
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from .models import (GoogleOrderM01,GoogleSettlementAllocationM01,CommerceReceiptM01,StudentCommissionM01,
                     SubscriptionPayment,StudentReferralAttribution,ReferralAttribution,StudentUser)
from .commerce_rules_m01 import reward_kobo, REWARDS
from .google_price_evidence_r34 import price_authorized
from cwic.models import BankStatementLine,BankMovement055m,JournalLine
from cwic.accounting055m import unmatched
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from cwic.finance_math051 import earned_amount
from cwic.services import post_journal,record_event


def eligible_order(order):
    from .google_tax_evidence_r45 import explicit_zero_tax
    from .google_proration_review_r47 import reviewed
    return (not reviewed(order) and explicit_zero_tax(order) and not order.purchase.receipt.sandbox and order.purchase.receipt.provider=='google' and order.state=='PROCESSED' and order.refund_kobo==0 and order.tax_kobo==0 and price_authorized(order) and type(order.developer_net_kobo) is int and 0<order.developer_net_kobo<=order.amount_kobo)


@transaction.atomic
def google_commission(order):
    """Called under buyer lock; no guess at missing history or overlapping periods."""
    order=GoogleOrderM01.objects.select_for_update(of=('self',)).select_related('purchase__receipt').get(pk=order.pk)
    from .google_promotion_r45 import funded_for
    if funded_for(order):return # no stacking with personal referral awards
    user=StudentUser.objects.select_for_update().get(pk=order.purchase.receipt.user_id)
    if order.state!='PROCESSED' or order.refund_kobo or order.purchase.receipt.sandbox:return
    mode=getattr(settings,'CW_STUDENT_CASH_REFERRALS','disabled')
    if mode not in ('all','plus') or user.has_complimentary_access:return
    attribution=StudentReferralAttribution.objects.select_related('referrer').filter(user=user).first()
    if not attribution or attribution.referrer_id==user.pk or attribution.created_at>order.service_start or ReferralAttribution.objects.filter(user=user).exists():return
    ref=attribution.referrer
    if not ref.is_active or not ref.email_verified or ref.is_staff or ref.is_superuser:return
    from .personal_policy_m13 import binding_for,accrue,legacy_student_reward_allowed
    binding=binding_for(user.pk)
    from .paid_referrer_r64 import qualifying_referrer
    if not qualifying_referrer(ref,binding,mode):return
    if binding:
        receipt,_=CommerceReceiptM01.objects.get_or_create(provider='google_order',reference=order.order_id,defaults={'user':user,'sandbox':False,'amount_kobo':order.amount_kobo,'state':'verified','expires_at':order.service_end})
        if receipt.user_id!=user.pk or receipt.sandbox or receipt.amount_kobo!=order.amount_kobo:raise ValueError('Order receipt identity conflict')
        try:accrue(binding,receipt)
        except ValueError:
            from .business_m09 import audit
            audit('personal_commission_review_required',{'binding':binding.pk,'receipt':receipt.pk})
        return
    if not legacy_student_reward_allowed(attribution):
        from .business_m09 import audit
        audit('legacy_commission_binding_review',{'attribution':attribution.pk})
        return
    # Chronological periods across both providers, excluding test receipts.
    paid=list(SubscriptionPayment.objects.filter(user=user,verified=True,plan='monthly').values_list('service_starts_at','service_ends_at','amount_ngn'))
    store=list(GoogleOrderM01.objects.filter(purchase__receipt__user=user,purchase__receipt__sandbox=False,state__in=['PROCESSED','PARTIALLY_REFUNDED','REFUNDED','PENDING_REFUND']).values_list('service_start','service_end','amount_kobo'))
    if any(a is None or b is None for a,b,_ in paid):return
    periods=[(a,b,int(n)*100) for a,b,n in paid]+store
    periods.sort(key=lambda p:p[0])
    if not periods or periods[0][2]!=30000 or any(a>=b for a,b,_ in periods) or any(periods[i][1]>periods[i+1][0] for i in range(len(periods)-1)):return
    period=next((i+1 for i,(a,b,n) in enumerate(periods) if (a,b,n)==(order.service_start,order.service_end,order.amount_kobo)),0)
    amount=reward_kobo(period,order.amount_kobo,live=True,eligible=True,partner=False)
    if not amount:return
    receipt,_=CommerceReceiptM01.objects.get_or_create(provider='google_order',reference=order.order_id,defaults={'user':user,'sandbox':False,'amount_kobo':order.amount_kobo,'state':'verified','expires_at':order.service_end})
    if receipt.user_id!=user.pk or receipt.sandbox or receipt.amount_kobo!=order.amount_kobo:raise ValueError('Order receipt identity conflict')
    from .personal_policy_m13 import accrue_legacy
    accrue_legacy(receipt,ref,period,amount)


@transaction.atomic
def allocate(actor,statement_id,order_ids,evidence,refund_event_ids=None):
    """MFA enforced in owner HTTP boundary. Exact whole NGN orders, actual bank credit."""
    from .withdrawals_m01 import require_owner
    require_owner(actor)
    if not getattr(settings,'CW_GOOGLE_SETTLEMENT_ENABLED',False) or settings.DEBUG:raise ValueError('Settlement posting disabled')
    if not isinstance(order_ids,list) or not 1<=len(order_ids)<=500 or any(type(i) is not int or i<=0 for i in order_ids) or len(set(order_ids))!=len(order_ids):raise ValueError('Unique order IDs required')
    from .models import CampusBusinessSettings
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    check(actor,line.bank_reference,line.occurred_at,evidence);source_evidence(evidence)
    if not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Bank credit already matched')
    buyer_ids=set(GoogleOrderM01.objects.filter(pk__in=order_ids).values_list('purchase__receipt__user_id',flat=True))
    list(StudentUser.objects.select_for_update().filter(pk__in=buyer_ids).order_by('pk'))
    orders=list(GoogleOrderM01.objects.select_for_update().select_related('purchase__receipt__user').filter(pk__in=order_ids).order_by('pk'))
    if len(orders)!=len(order_ids) or any(not eligible_order(o) or o.event_at>line.occurred_at or o.reconciled_at is None or o.reconciled_at<timezone.now()-timedelta(hours=24) or (o.reconciliation_attempt_at is not None and o.reconciled_at<o.reconciliation_attempt_at) or o.purchase.receipt.user_id not in buyer_ids for o in orders):raise ValueError('Independently refreshed, qualifying NGN orders required')
    if GoogleSettlementAllocationM01.objects.filter(order__in=orders).exists():raise ValueError('Order already allocated')
    from .google_itemised_settlement_r46 import has_itemised
    if any(has_itemised(o) for o in orders):raise ValueError('Order already booked through reviewed itemised Google settlement')
    from .google_netted_settlement_r45 import refund_items, ITEM_KIND
    from .google_netted_rules_r45 import settlement_posting
    refund_event_ids=[] if refund_event_ids is None else refund_event_ids
    deductions=refund_items(refund_event_ids,line,incoming=order_ids)
    gross=sum(o.amount_kobo for o in orders);net=line.signed_kobo
    posting,deducted=settlement_posting([(o.pk,o.developer_net_kobo) for o in orders],gross,net,deductions)
    # Gross receipt journals and bank allocation are atomic. The differential is
    # accepted only with reviewed provider settlement statement evidence.
    for o in orders:
        post_journal(reference=f'google-order:{o.pk}',occurred_at=line.occurred_at,description='Evidence-reviewed Google gross receipt',lines=[('provider_clearing',o.amount_kobo,0),('deferred_revenue',0,o.amount_kobo)])
    journal=post_journal(reference=f'google-settlement:{line.pk}',occurred_at=line.occurred_at,description='Owner-reviewed Google NGN bank allocation',lines=posting)
    movement=BankMovement055m.objects.create(statement=line,journal=journal,kind='google_settlement_m01',evidence_sha256=evidence,reviewed_by=actor)
    for o in orders:
        allocation=GoogleSettlementAllocationM01.objects.create(order=o,movement=movement,gross_kobo=o.amount_kobo,net_kobo=o.developer_net_kobo)
        from .google_promotion_r45 import settle_discount
        settle_discount(o,allocation)
        google_commission(o)
    payload={'movement':movement.pk,'orders':sorted(order_ids),'net_kobo':net,'evidence':evidence}
    if deductions:
        payload.update(refund_events=sorted(refund_event_ids),refund_deduction_kobo=deducted)
        for ident,_ in deductions:
            record_event(key=f'm14-google-refund-bank-item:{ident}',kind=ITEM_KIND,payload={'event':ident,'movement':movement.pk})
    record_event(key=f'google-settlement:{line.pk}',kind='finance.google_settlement_reviewed',payload=payload)
    if getattr(settings,'CW_M14_FINANCIAL_CORE_ENABLED',False):
        try:
            from .settled_evidence_m13 import capture_system
            capture_system('google',movement.pk)
        except Exception as exc:
            record_event(key=f'm13-evidence-review:google:{movement.pk}',kind='finance.reward_evidence_capture_review',payload={'provider':'google','movement':movement.pk,'error_type':type(exc).__name__})
    return movement


def recognize(limit=30):
    """Recognize earned portions of posted receipts in the open accounting period."""
    if not getattr(settings,'CW_GOOGLE_SETTLEMENT_ENABLED',False) or settings.DEBUG:raise ValueError('Google accounting disabled')
    from datetime import datetime,time,timezone as tz
    from .commerce_recovery_cases_m01 import observe
    from .worker_run056y import checkpoint
    if type(limit) is not int or not 1<=limit<=100:raise ValueError('Invalid batch')
    now=timezone.now();cutoff=datetime.combine(now.astimezone(tz.utc).date(),time.min,tzinfo=tz.utc)
    count=0
    from django.db.models import Exists,OuterRef,Value,CharField
    from django.db.models.functions import Concat,Cast
    from cwic.models import JournalEntry
    candidates=GoogleSettlementAllocationM01.objects.filter(order__refund_kobo=0,order__state='PROCESSED',order__service_start__lt=cutoff).annotate(done_ref=Concat(Value('google-earned-final:'),Cast('order_id',output_field=CharField())),day_ref=Concat(Value('google-earned:'),Cast('order_id',output_field=CharField()),Value(':'+cutoff.date().isoformat()))).filter(~Exists(JournalEntry.objects.filter(reference=OuterRef('done_ref'))),~Exists(JournalEntry.objects.filter(reference=OuterRef('day_ref')))).order_by('pk')
    for pk in list(candidates.values_list('pk',flat=True)[:limit]):
        checkpoint()
        with transaction.atomic():
            from .models import CampusBusinessSettings
            CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
            a=GoogleSettlementAllocationM01.objects.select_for_update().select_related('order','movement__statement').get(pk=pk)
            o=GoogleOrderM01.objects.select_for_update().get(pk=a.order_id)
            from .google_itemised_settlement_r46 import has_itemised
            if has_itemised(o):continue
            if o.refund_kobo or o.state!='PROCESSED':
                observe('google','settled_order_refund',o.order_id,reference=o.order_id);continue
            target=earned_amount(a.gross_kobo,o.service_start,o.service_end,cutoff)
            prior=JournalLine.objects.filter(account='subscription_revenue',entry__reference__startswith=f'google-earned:{o.pk}:').aggregate(n=Sum('credit_kobo'))['n'] or 0
            prior+=JournalLine.objects.filter(account='subscription_revenue',entry__reference=f'google-earned-final:{o.pk}').aggregate(n=Sum('credit_kobo'))['n'] or 0
            delta=target-prior
            if delta<0:raise ValueError('Recognition evidence conflict')
            if delta:
                ref=f'google-earned-final:{o.pk}' if target==a.gross_kobo else f'google-earned:{o.pk}:{cutoff.date().isoformat()}'
                post_journal(reference=ref,occurred_at=now,description='Earned Google service revenue',lines=[('deferred_revenue',delta,0),('subscription_revenue',0,delta)])
                count+=1
    return {'recognized':count}
