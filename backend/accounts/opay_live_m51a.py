"""Direct one-time OPay live subscription adapter (R286, hard-disabled).

Uses existing SubscriptionPayment, CommerceReceiptM01 and DomainEvent, and
existing financial writers. No recurring authorization, credential persistence,
refund endpoint or bank settlement is inferred from the payment status API.
"""
from datetime import timedelta
from uuid import uuid4
from urllib.parse import urlsplit
import hashlib
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .models import StudentUser,SubscriptionPayment,CommerceReceiptM01,CampusBusinessSettings
from . import opay_contract_m51a as contract
from .opay_contract_m51a import OPayContractError,Quote,LiveClient,LiveCredentials,authenticated_callback,corroborate_callback
from .payment_guard034 import OPAY_REFERENCE
from .opay_checkout_rules_m51a import recovery_order,sandbox_verdict,reconcile_transition
from cwic.models import DomainEvent
from cwic.services import record_event

RESERVATION='finance.opay_live_reservation_m51a'
ORDER='finance.opay_live_order_m51a'
SUCCESS='finance.opay_live_success_m51a'
INTERVAL=timedelta(minutes=5)


def require_contract():
    if contract.LIVE_CONTRACT_ACCEPTED is not True:raise OPayContractError('OPay production contract not accepted')


def credentials():
    require_contract()
    if settings.DEBUG:raise OPayContractError('Production credentials unavailable in debug')
    return LiveCredentials(getattr(settings,'CW_OPAY_LIVE_MERCHANT_ID',''),getattr(settings,'CW_OPAY_LIVE_SECRET',''))


def callback_url():
    value=contract._https_callback(getattr(settings,'CW_OPAY_LIVE_CALLBACK',''))
    p=urlsplit(value)
    if p.path!='/billing/opay/webhook/' or p.query:raise OPayContractError('Invalid live callback route')
    return value


def available(user, amount_kobo):
    if contract.LIVE_CONTRACT_ACCEPTED is not True:return False
    from .payment_control_r176 import allows
    from .group_f_r75 import activation_ready
    from .provider_prices_m10 import checkout_allowed
    from .platform_checkout_rules_m25c import verified_public_origin
    try:credentials();callback_url()
    except ValueError:return False
    return bool(not settings.DEBUG and getattr(settings,'CW_OPAY_LIVE_ENABLED',False) and activation_ready()
        and getattr(settings,'CW_SUBSCRIPTION_EXTERNAL_CHECKOUT',False)
        and verified_public_origin(getattr(settings,'CAMPUS_WALK_PUBLIC_URL',''))
        and allows('website') and user.is_active and user.email_verified and not user.is_staff and not user.is_superuser
        and checkout_allowed('paystack',amount_kobo,ignore_owner_switch=True))


def scheduled_readback_allowed():
    """No new production authorization; independent contract and release gate."""
    if contract.LIVE_CONTRACT_ACCEPTED is not True or settings.DEBUG or not getattr(settings,'CW_OPAY_LIVE_ENABLED',False):return False
    from .group_f_r75 import activation_ready
    if not activation_ready():return False
    try:credentials();callback_url()
    except ValueError:return False
    return True


def merchant_digest(merchant):
    if not isinstance(merchant,str) or not contract.ORDER.fullmatch(merchant):raise OPayContractError('Invalid merchant')
    return hashlib.sha256(('opay:live:'+merchant).encode()).hexdigest()


def reservation_payload(payment,quote,merchant):
    return {'reference':quote.reference,'account':quote.account_id,'amount_kobo':quote.amount_kobo,'method':quote.method,
            'merchant':merchant_digest(merchant),'environment':'live','payment':payment.pk}


def _lookup(key,kind):
    row=DomainEvent.objects.filter(key=key,kind=kind).first()
    if row is None:raise OPayContractError('Required OPay evidence unavailable')
    return row.payload


def _locked(reference,*,user_id=None):
    rows=CommerceReceiptM01.objects.filter(provider='opay',sandbox=False,reference=reference,payment__isnull=False)
    if user_id is not None:rows=rows.filter(user_id=user_id)
    loc=rows.values('pk','user_id','payment_id').first()
    if loc is None:raise OPayContractError('Unknown live reservation')
    StudentUser.objects.select_for_update().get(pk=loc['user_id'])
    row=rows.select_for_update().get(**loc)
    row.payment=SubscriptionPayment.objects.select_for_update().get(pk=row.payment_id)
    return row


def _bound(row,cred=None):
    p=row.payment
    if (row.sandbox or row.provider!='opay' or not OPAY_REFERENCE.fullmatch(row.reference)
            or p.user_id!=row.user_id or p.external_reference!=row.reference or p.plan!='monthly'
            or p.amount_ngn*100!=row.amount_kobo or p.quoted_amount_ngn!=p.amount_ngn
            or p.pricing_basis not in ('intro','standard')):raise OPayContractError('Live payment binding mismatch')
    b=_lookup('opay-live-reservation:'+row.reference,RESERVATION)
    q=Quote(row.reference,row.amount_kobo,str(row.user_id),b.get('method'))
    expected={'reference':q.reference,'account':q.account_id,'amount_kobo':q.amount_kobo,'method':q.method,
              'merchant':b.get('merchant'),'environment':'live','payment':p.pk}
    if (b!=expected or not isinstance(b['merchant'],str) or len(b['merchant'])!=64
            or (cred is not None and b['merchant']!=merchant_digest(cred.merchant_id))):raise OPayContractError('Live reservation identity mismatch')
    return q,b


def _order(q,b,*,allow_missing=False):
    event=DomainEvent.objects.filter(key='opay-live-order-reference:'+q.reference).first()
    if event is None and allow_missing:return None
    if event is None or event.kind!=ORDER:raise OPayContractError('Live order binding missing')
    order=event.payload.get('order')
    if not isinstance(order,str) or not contract.ORDER.fullmatch(order) or event.payload!={**b,'order':order}:raise OPayContractError('Live order binding mismatch')
    if _lookup('opay-order:live:'+order,ORDER)!=event.payload:raise OPayContractError('Live order claim mismatch')
    return order


def _claim(q,b,order):
    if not isinstance(order,str) or not contract.ORDER.fullmatch(order):raise OPayContractError('Invalid provider order')
    existing=_order(q,b,allow_missing=True)
    if existing is not None and existing!=order:raise OPayContractError('Conflicting live order')
    payload={**b,'order':order}
    record_event(key='opay-order:live:'+order,kind=ORDER,payload=payload)
    record_event(key='opay-live-order-reference:'+q.reference,kind=ORDER,payload=payload)


def require_live_evidence(payment):
    """Financial writers revalidate durable independent evidence, not a caller flag.

    Historical proofs are not tied to the current credential secret; rotation
    and stopping new checkout cannot invalidate correctly posted history.
    """
    require_contract()
    row=CommerceReceiptM01.objects.filter(payment_id=payment.pk,user_id=payment.user_id,provider='opay',sandbox=False,
        reference=payment.external_reference,amount_kobo=payment.amount_ngn*100,state__in=('pending','verified')).first()
    if row is None:raise OPayContractError('Live OPay receipt required')
    q,b=_bound(row);order=_order(q,b)
    evidence=_lookup('opay-live-success:'+q.reference,SUCCESS)
    if evidence!={**b,'order':order,'status':'SUCCESS','voided':False}:raise OPayContractError('Live OPay success proof mismatch')
    return row


def start(user,signed_quote,method):
    """Website-only one-time checkout. No early renewal or automatic wallet debit."""
    from .commercial_m01 import intro_eligible,pending_checkout,competing_subscription
    from .remote_enforcement_m11_r36 import pending_required
    from .plan_rules056 import new_sale_price
    from cwic.subscription_rules055i import snapshot
    cred=credentials();target=callback_url()
    if not isinstance(signed_quote,dict) or signed_quote.get('account')!=str(user.pk):raise OPayContractError('Invalid signed quote')
    CampusBusinessSettings.current()
    with transaction.atomic():
        user=StudentUser.objects.select_for_update().get(pk=user.pk)
        config=CampusBusinessSettings.objects.select_for_update().get(pk=1)
        eligible=intro_eligible(user);basis='intro' if eligible else 'standard'
        amount=new_sale_price(config,'monthly',intro_eligible=eligible)
        if (not available(user,amount*100) or signed_quote.get('monthly')!=amount or signed_quote.get('basis')!=basis
                or snapshot(user,timezone.now())['state'] in ('lifetime','complimentary','sponsored')
                or (user.paid_until and user.paid_until>timezone.now()) or (user.google_paid_until and user.google_paid_until>timezone.now())
                or pending_required(user,{'terms','privacy','subscription-refund'}) or pending_checkout(user)
                or competing_subscription(user,provider='opay')):raise OPayContractError('Live checkout requires an eligible account and current price')
        ref='opay_'+uuid4().hex
        promo=signed_quote.get('promo');redemption=None
        if promo is not None:
            from .promotions_m15 import reserve
            redemption=reserve(user,promo,ref)
            amount=redemption.charged_amount_kobo//100
        q=Quote(ref,amount*100,str(user.pk),method)
        payment=SubscriptionPayment.objects.create(user=user,plan='monthly',amount_ngn=amount,quoted_amount_ngn=amount,
            pricing_basis=basis,external_reference=ref)
        if redemption:
            from .promotions_m15 import bind_payment
            bind_payment(redemption,payment)
        row=CommerceReceiptM01.objects.create(user=user,payment=payment,provider='opay',sandbox=False,reference=ref,amount_kobo=q.amount_kobo,state='initial')
        b=reservation_payload(payment,q,cred.merchant_id)
        record_event(key='opay-live-reservation:'+ref,kind=RESERVATION,payload=b)
    status,instructions=LiveClient(cred).create(q,target,product_name='Campus Walk Plus')
    recovery_order(status,q)
    if status.status!='PENDING' or status.voided:raise OPayContractError('Unexpected create state')
    with transaction.atomic():
        row=_locked(ref,user_id=user.pk);current_q,current_b=_bound(row,cred)
        if (current_q,current_b)!=(q,b):raise OPayContractError('Live reservation changed')
        _claim(q,b,status.order_no)
        if row.state in ('review','verified'):return {}
        if row.state not in ('initial','pending'):raise OPayContractError('Live reservation changed')
        row.state='pending';row.save(update_fields=['state','checked_at'])
    if 'qr_text' in instructions:
        from .opay_checkout_m51a import _qr_image
        return {'qr_image':_qr_image(instructions['qr_text'])}
    return instructions


def reconcile(reference,*,user_id=None,signed=None,scheduled_receipt_id=None):
    if not isinstance(reference,str) or not OPAY_REFERENCE.fullmatch(reference):raise OPayContractError('Invalid reference')
    if scheduled_receipt_id is not None and (signed is not None or not scheduled_readback_allowed()):raise OPayContractError('Scheduled live readback unavailable')
    cred=credentials()
    with transaction.atomic():
        row=_locked(reference,user_id=user_id)
        if scheduled_receipt_id is not None:
            if row.pk!=scheduled_receipt_id or not scheduled_readback_allowed():raise OPayContractError('Scheduled live reservation changed')
            if row.state in ('verified','review'):return 'superseded' if row.state=='verified' else 'review'
        q,b=_bound(row,cred);order=_order(q,b,allow_missing=True)
        if signed is not None and (signed.get('reference')!=reference or signed.get('amount')!=str(q.amount_kobo)
                or signed.get('currency')!='NGN' or (order and signed.get('transactionId')!=order)):raise OPayContractError('Callback identity mismatch')
        if row.state=='review':return 'review'
        if signed is None and row.payment.checkout_checked_at and row.payment.checkout_checked_at>timezone.now()-INTERVAL:
            return 'verified' if row.state=='verified' else 'throttled'
        stamp=timezone.now();row.payment.checkout_checked_at=stamp;row.payment.save(update_fields=['checkout_checked_at'])
    client=LiveClient(cred)
    status=client.status(q,order) if order else client.status_by_reference(q)
    recovered=recovery_order(status,q,signed)
    verdict=sandbox_verdict(status,q,recovered)
    if signed is not None:
        if signed.get('refunded') is True or signed.get('status') in ('FAIL','CLOSE'):verdict='review'
        elif verdict=='verified':corroborate_callback(signed,status,q,recovered)
    if scheduled_receipt_id is not None:
        from .worker_run056y import checkpoint
        checkpoint()
    with transaction.atomic():
        row=_locked(reference,user_id=q.account_id)
        if scheduled_receipt_id is not None and (row.pk!=scheduled_receipt_id or not scheduled_readback_allowed()):raise OPayContractError('Scheduled live authorization changed')
        cq,cb=_bound(row,cred)
        if (cq,cb)!=(q,b):raise OPayContractError('Live reservation changed')
        current_order=_order(q,b,allow_missing=True)
        if current_order is not None and current_order!=recovered:raise OPayContractError('Live order changed')
        state=reconcile_transition(row.state,verdict,superseded=row.payment.checkout_checked_at!=stamp)
        if state=='superseded':return state
        _claim(q,b,recovered)
        if state=='review':
            # A void/refund indication does not prove a cash amount or authorize a reversal.
            row.state='review';row.save(update_fields=['state','checked_at'])
            row.payment.checkout_resolution='review';row.payment.save(update_fields=['checkout_resolution'])
            return 'review'
        if state=='verified':
            if row.state=='verified':return 'verified'
            if verdict!='verified':raise OPayContractError('Independent successful status required')
            row.state='pending';row.save(update_fields=['state','checked_at'])
            record_event(key='opay-live-success:'+q.reference,kind=SUCCESS,payload={**b,'order':recovered,'status':'SUCCESS','voided':False})
            from .commerce_m01 import settle_live_checkout
            settle_live_checkout(row.payment,'opay')
            return 'verified'
        row.state='pending';row.save(update_fields=['state','checked_at'])
        return 'pending'


def callback(raw):
    try:cred=credentials();signed=authenticated_callback(raw,cred.secret)
    except OPayContractError as exc:raise PermissionError('Invalid or unavailable live OPay callback') from exc
    from .opay_commercial_live_m51a import callback_identity, reconcile as commercial_reconcile
    from .opay_sponsor_m51a import callback_agreement, reconcile as sponsor_reconcile
    identity=callback_identity(signed['reference'])
    sponsor=callback_agreement(signed['reference'])
    if identity is not None and sponsor is not None:raise OPayContractError('Conflicting payment reservation')
    if sponsor is not None:return sponsor_reconcile(sponsor,signed=signed)
    if identity is not None:return commercial_reconcile(identity,signed=signed)
    return reconcile(signed['reference'],signed=signed)


def reconcile_for_user(user):
    row=CommerceReceiptM01.objects.filter(user=user,provider='opay',sandbox=False,payment__isnull=False).exclude(state='verified').order_by('pk').first()
    row=row or CommerceReceiptM01.objects.filter(user=user,provider='opay',sandbox=False,payment__isnull=False).order_by('-pk').first()
    if not row:raise OPayContractError('Unknown live OPay receipt')
    return reconcile(row.reference,user_id=user.pk)
