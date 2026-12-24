"""Budget-controlled Paystack web promotions with reserved/settled/reversed discounts.
Google Play promotions remain provider-managed subscription offers; this module
never attempts to discount an in-app purchase outside Google Play.
"""
import re
from django.conf import settings
from datetime import timedelta
from django.db import transaction
from django.db.models import Sum,Q,F,Exists,OuterRef
from django.utils import timezone
from .models import (CommercialPromotionM15,CommercialPromotionRedemptionM15,
                     BusinessPolicyM09,SubscriptionPayment,CommerceScanCursorM01)
from cwic.models import PaymentReversal055k
from .business_m09 import owner,current,audit
from .business_rules_m09 import integer,validate

from .promotion_rules_m15 import MINIMUM_CHARGE_KOBO,discount_quote,charged_refund_credit,reservation_matches


def _code(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Z0-9][A-Z0-9_-]{2,31}',value.strip().upper()):
        raise ValueError('Promotion code must contain 3–32 letters, numbers, hyphens or underscores')
    return value.strip().upper()


def _discount(campaign,base_kobo):
    remaining=campaign.budget_kobo-campaign.spent_kobo-campaign.reserved_kobo
    return discount_quote(integer(base_kobo,MINIMUM_CHARGE_KOBO+100),campaign.discount_bps,campaign.fixed_discount_kobo,remaining)['discount_kobo']


def quote(user,code,base_kobo,now=None,*,provider='paystack_web'):
    if provider not in ('paystack_web','opay_web'):raise ValueError('Unsupported promotion provider')
    if provider=='opay_web':
        from .opay_live_m51a import require_contract
        require_contract()
    now=now or timezone.now();code=_code(code)
    if settings.DEBUG or not getattr(settings,'CW_M15_PROMOTIONS_ENABLED',False):raise ValueError('Promotional checkout is disabled')
    campaign=CommercialPromotionM15.objects.filter(code=code,state='active').first()
    if not campaign or not campaign.starts_at<=now<campaign.ends_at:raise ValueError('Promotion is not currently available')
    # Do not stack a marketing discount with ordinary, partner or ambassador cash
    # commissions. This protects the published reward liabilities and gross margin.
    from .models import StudentReferralAttribution,ReferralAttribution,ReferralPolicyBindingM13
    if (StudentReferralAttribution.objects.filter(user=user).exists() or ReferralAttribution.objects.filter(user=user).exists()
            or ReferralPolicyBindingM13.objects.filter(attribution__user_id=user.pk).exists()):
        raise ValueError('Promotion cannot be combined with referral or ambassador commission attribution')
    if CommercialPromotionRedemptionM15.objects.filter(campaign=campaign,user=user,state__in=['reserved','settled','review']).count()>=campaign.max_per_user:
        raise ValueError('Promotion already used or reserved for this account')
    active_count=CommercialPromotionRedemptionM15.objects.filter(campaign=campaign,state__in=['reserved','settled','review']).count()
    if active_count>=campaign.max_redemptions:raise ValueError('Promotion redemption limit reached')
    discount=_discount(campaign,base_kobo)
    if campaign.spent_kobo+campaign.reserved_kobo+discount>campaign.budget_kobo:raise ValueError('Promotion budget is exhausted')
    return {'campaign_id':campaign.pk,'code':campaign.code,'base_amount_kobo':base_kobo,
            'discount_kobo':discount,'charged_amount_kobo':base_kobo-discount,
            'provider':provider,'policy_id':campaign.policy_id}


@transaction.atomic
def create_campaign(actor,*,code,title,discount_bps,fixed_discount_kobo,budget_kobo,max_redemptions,max_per_user,starts_at,ends_at,reason):
    owner(actor,lock=True)
    if not isinstance(reason,str) or not 10<=len(reason.strip())<=240:raise ValueError('Promotion approval reason required')
    code=_code(code);integer(discount_bps,0,10000);integer(fixed_discount_kobo,0);integer(budget_kobo,100,10**12)
    integer(max_redemptions,1,1000000);integer(max_per_user,1,10)
    if bool(discount_bps)==bool(fixed_discount_kobo):raise ValueError('Specify exactly one discount method')
    if not isinstance(title,str) or not 1<=len(title.strip())<=120:raise ValueError('Promotion title required')
    if starts_at is None or ends_at is None or timezone.is_naive(starts_at) or timezone.is_naive(ends_at) or starts_at>=ends_at or ends_at<=timezone.now():raise ValueError('Valid future promotion window required')
    policy,p=current()
    if not policy:raise ValueError('Publish a business policy first')
    row=CommercialPromotionM15.objects.create(code=code,title=title.strip(),policy=policy,discount_bps=discount_bps,
        fixed_discount_kobo=fixed_discount_kobo,budget_kobo=budget_kobo,max_redemptions=max_redemptions,
        max_per_user=max_per_user,starts_at=starts_at,ends_at=ends_at,created_by=actor,reason=reason.strip())
    audit('promotion_campaign_created',{'campaign':row.pk,'code':code,'budget_kobo':budget_kobo,'policy':policy.pk})
    return row


@transaction.atomic
def set_campaign_state(actor,campaign_id,state,reason):
    owner(actor,lock=True)
    if state not in ('active','paused','ended') or not isinstance(reason,str) or not 10<=len(reason.strip())<=240:raise ValueError('Valid state and reason required')
    row=CommercialPromotionM15.objects.select_for_update().get(pk=campaign_id)
    if state=='active':
        if settings.DEBUG or not getattr(settings,'CW_M15_PROMOTIONS_ENABLED',False):raise ValueError('Promotional checkout is disabled in this environment')
        if row.ends_at<=timezone.now() or row.spent_kobo+row.reserved_kobo>=row.budget_kobo:raise ValueError('Expired or exhausted promotion cannot be activated')
        validate(row.policy.configuration)
    row.state=state;row.reason=reason.strip();row.save(update_fields=['state','reason'])
    audit('promotion_campaign_state',{'campaign':row.pk,'state':state,'actor':str(actor.pk)})
    return row


@transaction.atomic
def reserve(user,expected_quote,reference,expires_at=None):
    if not isinstance(expected_quote,dict) or expected_quote.get('provider') not in ('paystack_web','opay_web'):raise ValueError('Signed web promotion quote required')
    provider=expected_quote['provider']
    from .payment_guard034 import is_opay_reference
    if is_opay_reference(reference)!=(provider=='opay_web'):raise ValueError('Promotion provider mismatch')
    if provider=='opay_web':
        from .opay_live_m51a import require_contract
        require_contract()
    # Match the checkout lock order and derive the base price again inside
    # this reservation boundary, not from a supplied promotion quote.
    from .models import StudentUser, CampusBusinessSettings
    from .commercial_m01 import intro_eligible
    from .plan_rules056 import new_sale_price
    user=StudentUser.objects.select_for_update().filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if user is None or user.has_complimentary_access:raise PermissionError('Verified student required')
    CampusBusinessSettings.current()
    business=CampusBusinessSettings.objects.select_for_update().get(pk=1)
    campaign=CommercialPromotionM15.objects.select_for_update().get(pk=integer(expected_quote.get('campaign_id'),1))
    if not isinstance(reference,str) or not 1<=len(reference)<=120:raise ValueError('Checkout reference required')
    row=CommercialPromotionRedemptionM15.objects.filter(reference=reference).first()
    if row:
        if row.user_id!=user.pk or row.campaign_id!=campaign.pk or row.state not in ('reserved','settled') or not reservation_matches(expected_quote,campaign_id=campaign.pk,policy_id=campaign.policy_id,code=campaign.code,base=row.base_amount_kobo,discount=row.discount_kobo,charged=row.charged_amount_kobo,provider=provider):raise ValueError('Promotion reference conflict')
        return row
    base=new_sale_price(business,'monthly',intro_eligible=intro_eligible(user))*100
    if expected_quote.get('base_amount_kobo')!=base:raise ValueError('Promotion base price changed')
    actual=quote(user,campaign.code,base,provider=provider)
    if actual!=expected_quote:raise ValueError('Promotion quote changed; refresh the checkout')
    active_count=CommercialPromotionRedemptionM15.objects.filter(campaign=campaign,state__in=['reserved','settled','review']).count()
    user_count=CommercialPromotionRedemptionM15.objects.filter(campaign=campaign,user=user,state__in=['reserved','settled','review']).count()
    if active_count>=campaign.max_redemptions or user_count>=campaign.max_per_user:raise ValueError('Promotion redemption capacity reached')
    discount=actual['discount_kobo']
    if campaign.spent_kobo+campaign.reserved_kobo+discount>campaign.budget_kobo:raise ValueError('Promotion budget changed during checkout')
    expires_at=expires_at or timezone.now()+timedelta(hours=24)
    if timezone.is_naive(expires_at) or expires_at<=timezone.now() or expires_at>timezone.now()+timedelta(days=2):raise ValueError('Invalid promotion reservation expiry')
    campaign.reserved_kobo+=discount;campaign.save(update_fields=['reserved_kobo'])
    return CommercialPromotionRedemptionM15.objects.create(campaign=campaign,user=user,reference=reference,
        base_amount_kobo=actual['base_amount_kobo'],discount_kobo=discount,charged_amount_kobo=actual['charged_amount_kobo'],
        expires_at=expires_at)


def _locked_redemption(query):
    # Campaign is the common quota lock; avoid locking nullable joined payment rows.
    identity=query.values('pk','campaign_id').first()
    if identity is None:return None
    CommercialPromotionM15.objects.select_for_update().get(pk=identity['campaign_id'])
    return CommercialPromotionRedemptionM15.objects.select_for_update(of=('self',)).select_related('campaign','payment').get(pk=identity['pk'])


@transaction.atomic
def bind_payment(redemption,payment):
    row=_locked_redemption(CommercialPromotionRedemptionM15.objects.filter(pk=redemption.pk))
    if row is None or row.user_id!=payment.user_id or payment.amount_ngn*100!=row.charged_amount_kobo or payment.external_reference!=row.reference:
        raise ValueError('Promotion payment binding mismatch')
    if row.payment_id and row.payment_id!=payment.pk:raise ValueError('Promotion already bound to another payment')
    row.payment=payment;row.save(update_fields=['payment'])
    return row


def _verify_discount_journal(row,payment):
    from cwic.models import JournalEntry
    if (row.payment_id!=payment.pk or row.settled_at is None or payment.verified_at is None
            or row.base_amount_kobo!=row.discount_kobo+row.charged_amount_kobo):
        raise ValueError('Promotion settlement identity conflict')
    journal=JournalEntry.objects.filter(reference=f'm15-promo-discount:{row.pk}').first()
    expected=[('subscription_discount_expense',row.discount_kobo,0),('subscription_revenue',0,row.discount_kobo)]
    if (not journal or journal.occurred_at!=payment.verified_at
            or journal.description!='Recognize approved subscription promotion discount against gross revenue'
            or sorted(journal.lines.values_list('account','debit_kobo','credit_kobo'))!=expected):
        raise ValueError('Promotion discount journal is missing or inconsistent')


def _verified_refunds(row):
    from .paystack_refund_evidence_r37 import verified_total
    from cwic.models import JournalEntry
    _verify_discount_journal(row,row.payment)
    total=verified_total(row.payment)
    # Independently verify each earlier promotion refund posting and the exact
    # cumulative target encoded in its reference. Never regenerate missing rows.
    prefix=f'm15-promo-refund:{row.pk}:'
    prior=0;postings=[]
    rows=list(JournalEntry.objects.filter(reference__startswith=prefix)[:501])
    if len(rows)>500:raise ValueError('Promotion refund postings exceed safe review capacity')
    for journal in rows:
        suffix=journal.reference[len(prefix):]
        if not suffix.isascii() or not suffix.isdecimal() or len(suffix)>20:raise ValueError('Promotion reversal reference conflict')
        postings.append((int(suffix),journal))
    for target,journal in sorted(postings,key=lambda item:item[0]):
        delta=target-prior
        if (delta<=0 or target>row.discount_kobo or journal.description!='Reverse earned subscription promotion discount after verified refund'
                or sorted(journal.lines.values_list('account','debit_kobo','credit_kobo'))!=[('subscription_discount_expense',0,delta),('subscription_revenue',delta,0)]):
            raise ValueError('Promotion reversal journal conflict')
        prior=target
    if prior!=row.reversed_kobo:raise ValueError('Promotion reversal counter conflicts with journal')
    return total


@transaction.atomic
def settle_payment(payment,receipt=None):
    row=_locked_redemption(CommercialPromotionRedemptionM15.objects.filter(reference=payment.external_reference))
    if not row:return None
    from .payment_guard034 import is_opay_reference
    if (receipt and (receipt.state!='verified' or (receipt.provider=='opay')!=is_opay_reference(receipt.reference))):
        raise ValueError('Promotion requires verified receipt from its original provider')
    if payment.user_id!=row.user_id or payment.amount_ngn*100!=row.charged_amount_kobo or not payment.verified or payment.verified_at is None or not receipt or receipt.sandbox or receipt.provider not in ('paystack','opay') or receipt.user_id!=row.user_id or receipt.payment_id!=payment.pk or receipt.reference!=row.reference or receipt.amount_kobo!=row.charged_amount_kobo or (row.payment_id is not None and row.payment_id!=payment.pk):
        row.state='review';row.save(update_fields=['state']);raise ValueError('Verified Paystack receipt does not match promotion reservation')
    if receipt.provider=='opay':
        from .opay_live_m51a import require_live_evidence
        require_live_evidence(payment)
    if row.state in ('settled','reversed'):
        total=_verified_refunds(row)
        charged_refund_credit(row.base_amount_kobo,row.discount_kobo,row.charged_amount_kobo,total,row.reversed_kobo)
        if row.state=='reversed' and row.reversed_kobo!=row.discount_kobo:raise ValueError('Terminal promotion reversal is incomplete')
        return row
    if row.state!='reserved' or row.campaign.reserved_kobo<row.discount_kobo:raise ValueError('Promotion reservation requires owner review')
    campaign=CommercialPromotionM15.objects.select_for_update().get(pk=row.campaign_id)
    if campaign.reserved_kobo<row.discount_kobo:raise ValueError('Promotion budget reservation is inconsistent')
    campaign.reserved_kobo-=row.discount_kobo;campaign.spent_kobo+=row.discount_kobo
    campaign.save(update_fields=['reserved_kobo','spent_kobo'])
    row.payment=payment;row.state='settled';row.settled_at=timezone.now();row.save(update_fields=['payment','state','settled_at'])
    from cwic.services import post_journal
    post_journal(reference=f'm15-promo-discount:{row.pk}',occurred_at=payment.verified_at,
        description='Recognize approved subscription promotion discount against gross revenue',
        lines=[('subscription_discount_expense',row.discount_kobo,0),('subscription_revenue',0,row.discount_kobo)])
    audit('promotion_redemption_settled',{'redemption':row.pk,'campaign':campaign.pk,'discount_kobo':row.discount_kobo,'payment':payment.pk})
    return row


@transaction.atomic
def release_failed_checkout(reference,reason):
    from .models import SubscriptionPayment
    payment=SubscriptionPayment.objects.select_for_update().filter(external_reference=reference).first()
    row=_locked_redemption(CommercialPromotionRedemptionM15.objects.filter(reference=reference))
    if row is None:raise ValueError('Unknown promotion reference')
    if not isinstance(reason,str) or not 10<=len(reason.strip())<=240:raise ValueError('Provider failure evidence required')
    if row.state=='released':return row
    if row.state!='reserved' or row.payment_id is None or payment is None or row.payment_id!=payment.pk or payment.verified or payment.checkout_resolution!='retryable':
        raise ValueError('Only a provider-confirmed retryable checkout can release its reservation')
    campaign=CommercialPromotionM15.objects.select_for_update().get(pk=row.campaign_id)
    campaign.reserved_kobo-=row.discount_kobo
    if campaign.reserved_kobo<0:raise ValueError('Promotion reserved budget invariant failed')
    campaign.save(update_fields=['reserved_kobo'])
    row.state='released';row.save(update_fields=['state'])
    audit('promotion_redemption_released',{'redemption':row.pk,'reason':reason.strip()[:240]})
    return row


@transaction.atomic
def reconcile_refunds(limit=100):
    if type(limit) is not int or not 1<=limit<=500:raise ValueError('Invalid promotion refund batch')
    # Rotate through every settled/reversed redemption, not just timestamps.
    # A refund transaction may commit after an earlier timestamp watermark.
    cursor,_=CommerceScanCursorM01.objects.get_or_create(name='m15-promo-refund-rotation')
    cursor=CommerceScanCursorM01.objects.select_for_update().get(pk=cursor.pk)
    previous=cursor.window_start
    rows=list(CommercialPromotionRedemptionM15.objects.filter(state__in=['settled','reversed'],payment__isnull=False,pk__gt=previous).order_by('pk').values_list('pk',flat=True)[:limit])
    checked=reversed_count=0
    for pk in rows:
        row=_locked_redemption(CommercialPromotionRedemptionM15.objects.filter(pk=pk))
        if row is None or row.state not in ('settled','reversed'):continue
        try:
            total=_verified_refunds(row)
            delta,target=charged_refund_credit(row.base_amount_kobo,row.discount_kobo,row.charged_amount_kobo,total,row.reversed_kobo)
        except ValueError:
            row.state='review';row.save(update_fields=['state']);continue
        if delta>0:
            campaign=CommercialPromotionM15.objects.select_for_update().get(pk=row.campaign_id)
            if campaign.spent_kobo<delta:
                row.state='review';row.save(update_fields=['state']);continue
            campaign.spent_kobo-=delta;campaign.save(update_fields=['spent_kobo'])
            from cwic.services import post_journal
            post_journal(reference=f'm15-promo-refund:{row.pk}:{target}',occurred_at=timezone.now(),
                description='Reverse earned subscription promotion discount after verified refund',
                lines=[('subscription_revenue',delta,0),('subscription_discount_expense',0,delta)])
            row.reversed_kobo=target
            if target>=row.discount_kobo:row.state='reversed'
            row.last_reconciled_at=timezone.now()
            row.save(update_fields=['reversed_kobo','state','last_reconciled_at']);reversed_count+=1
        else:
            if target>=row.discount_kobo:row.state='reversed'
            row.last_reconciled_at=timezone.now();row.save(update_fields=['state','last_reconciled_at'])
        checked+=1
    next_cursor=rows[-1] if len(rows)==limit else 0
    if not CommerceScanCursorM01.objects.filter(pk=cursor.pk,window_start=previous).update(window_start=next_cursor,updated_at=timezone.now()):raise ValueError('Concurrent promotion refund cursor change')
    return {'checked':checked,'reversed':reversed_count,'next_cursor':next_cursor,'money_moved':False}


def release_retryable_reservations(limit=100):
    if type(limit) is not int or not 1<=limit<=500:raise ValueError('Invalid promotion reservation batch')
    rows=list(CommercialPromotionRedemptionM15.objects.filter(state='reserved',payment__checkout_resolution='retryable').order_by('created_at','pk').values_list('reference',flat=True)[:limit])
    released=0
    for ref in rows:
        try:release_failed_checkout(ref,'Paystack provider reconciliation confirmed the checkout as retryable')
        except ValueError:continue
        released+=1
    return {'checked':len(rows),'released':released,'money_moved':False}
