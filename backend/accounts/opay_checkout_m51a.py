"""Account-bound OPay SANDBOX checkout using the existing payment/receipt/outbox.

No live provider path, recurring mandate, cash ledger or entitlement writer.
A remote create with an uncertain result leaves a durable blocking reservation.
"""
from datetime import timedelta
from uuid import uuid4
from urllib.parse import urlsplit
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .models import CampusBusinessSettings, StudentUser, SubscriptionPayment, CommerceReceiptM01
from .opay_contract_m51a import (SandboxCredentials, SandboxClient, Quote, OPayContractError,
                                authenticated_callback, corroborate_callback, _https_callback)
from .opay_checkout_rules_m51a import reservation_binding, bound_quote, sandbox_verdict, assert_order, recovery_order, reconcile_transition, sandbox_subscription_basis, commercial_binding
from .payment_guard034 import OPAY_REFERENCE

BINDING='finance.opay_sandbox_reservation_m51a'
ORDER='finance.opay_sandbox_order_m51a'
COMMERCIAL='finance.opay_sandbox_commercial_m51a'
INTERVAL=timedelta(minutes=5)


def credentials(*,new=False):
    if not settings.DEBUG or not getattr(settings,'CW_COMMERCE_SANDBOX',False):
        raise OPayContractError('OPay sandbox unavailable')
    if new and not getattr(settings,'CW_OPAY_SANDBOX_ENABLED',False):
        raise OPayContractError('OPay sandbox disabled')
    return SandboxCredentials(getattr(settings,'CW_OPAY_SANDBOX_MERCHANT_ID',''),
                              getattr(settings,'CW_OPAY_SANDBOX_SECRET',''),True)


def callback_url():
    url=_https_callback(getattr(settings,'CW_OPAY_SANDBOX_CALLBACK',''))
    parsed=urlsplit(url)
    if parsed.path!='/billing/opay/webhook/' or parsed.query:raise OPayContractError('Invalid sandbox callback route')
    return url


def sandbox_configured(*,new=False):
    try:
        credentials(new=new);callback_url()
    except OPayContractError:return False
    return True


def available(user,amount_kobo):
    from .commerce_m01 import sandbox_allowed
    from .payment_control_r176 import allows
    from .provider_prices_m10 import checkout_allowed
    try:
        credentials(new=True);callback_url()
    except OPayContractError:return False
    return bool(sandbox_allowed(user) and not user.is_superuser and allows('website') and allows('opay_sandbox')
                and checkout_allowed('paystack',amount_kobo,ignore_owner_switch=True))


def pending(user, *, exclude_payment_id=None):
    # A payment flag alone cannot release a competing-provider hold. Require
    # a matching, independently reconciled sandbox receipt; any inconsistency
    # (including an impossible live-verified OPay payment) remains blocking.
    from django.db.models import Exists, OuterRef, F
    confirmed = CommerceReceiptM01.objects.filter(
        payment_id=OuterRef('pk'), user_id=OuterRef('user_id'),
        reference=OuterRef('external_reference'), provider='opay',
        sandbox=True, state='verified', amount_kobo=OuterRef('amount_ngn') * 100)
    live=CommerceReceiptM01.objects.filter(payment_id=OuterRef('pk'),user_id=OuterRef('user_id'),
        reference=OuterRef('external_reference'),provider='opay',sandbox=False,state='verified',
        amount_kobo=OuterRef('amount_ngn')*100,expires_at=OuterRef('service_ends_at'))
    rows=SubscriptionPayment.objects.filter(user=user,external_reference__startswith='opay_').annotate(
        matching_sandbox_receipt=Exists(confirmed),matching_live_receipt=Exists(live))
    if exclude_payment_id is not None:rows=rows.exclude(pk=exclude_payment_id)
    rows=rows.exclude(verified=False,checkout_resolution='settled',plan='monthly',amount_ngn__gt=0,
        quoted_amount_ngn=F('amount_ngn'),matching_sandbox_receipt=True)
    from . import opay_contract_m51a as contract
    if contract.LIVE_CONTRACT_ACCEPTED is not True:return rows.exists()
    from .opay_live_m51a import require_live_evidence
    for payment in rows.iterator():
        if not (payment.verified and payment.checkout_resolution=='settled' and payment.matching_live_receipt):return True
        try:require_live_evidence(payment)
        except ValueError:return True
    return False


def _locked_reservation(reference, *, user_id=None, receipt_id=None):
    """Lock the account before its OPay receipt/payment, in the same domain
    used by competing checkout and settlement. Call only inside atomic().

    The initial read locates the lock owner; re-resolve under the account
    lock and verify the original identity before any state transition.
    Network I/O remains outside these transactions.
    """
    rows=CommerceReceiptM01.objects.filter(provider='opay',sandbox=True,
        reference=reference)
    if user_id is not None:rows=rows.filter(user_id=user_id)
    if receipt_id is not None:rows=rows.filter(pk=receipt_id)
    locator=rows.values('pk','user_id','payment_id').first()
    if locator is None:raise OPayContractError('Unknown sandbox reservation')
    StudentUser.objects.select_for_update().get(pk=locator['user_id'])
    row=rows.select_for_update().filter(
        pk=locator['pk'],user_id=locator['user_id'],payment_id=locator['payment_id']).first()
    if row is None:raise OPayContractError('Reservation changed')
    if row.payment_id:
        row.payment=SubscriptionPayment.objects.select_for_update().get(pk=row.payment_id)
    return row


def _binding(row, cred):
    from cwic.models import DomainEvent
    if not row.sandbox or row.provider!='opay' or not OPAY_REFERENCE.fullmatch(row.reference):
        raise OPayContractError('Invalid sandbox payment binding')
    if row.payment_id:
        if (row.payment.external_reference!=row.reference or row.payment.user_id!=row.user_id
                or row.payment.verified or row.payment.plan!='monthly'
                or row.payment.quoted_amount_ngn!=row.payment.amount_ngn
                or row.payment.amount_ngn*100!=row.amount_kobo):
            raise OPayContractError('Invalid sandbox subscription binding')
    else:
        invoice=DomainEvent.objects.filter(key='opay-commercial-reference:'+row.reference,kind=COMMERCIAL).first()
        if not invoice:raise OPayContractError('Commercial reservation evidence missing')
        p=invoice.payload
        if not isinstance(p,dict) or set(p)!={'campaign','invoice','route','account','amount_kobo','reference','environment'}:
            raise OPayContractError('Invalid commercial reservation evidence')
        expected=commercial_binding(campaign=p['campaign'],invoice=p['invoice'],route=p['route'],
            account=row.user_id,amount_kobo=row.amount_kobo,reference=row.reference)
        if p!=expected or not DomainEvent.objects.filter(key='opay-commercial-campaign:'+p['campaign'],kind=COMMERCIAL,payload=p).exists():
            raise OPayContractError('Commercial reservation identity mismatch')
    event=DomainEvent.objects.filter(key='opay-reservation:'+row.reference,kind=BINDING).first()
    if not event:raise OPayContractError('Reservation evidence missing')
    return bound_quote(event.payload,reference=row.reference,account=row.user_id,amount_kobo=row.amount_kobo,merchant=cred.merchant_id)


def _order(row, quote, *, allow_unbound=False):
    from cwic.models import DomainEvent
    event=DomainEvent.objects.filter(key='opay-order-reference:'+row.reference,kind=ORDER).first()
    if event is None and allow_unbound and row.state=='initial' and not DomainEvent.objects.filter(key='opay-order-reference:'+row.reference).exists():return None
    if not event or not isinstance(event.payload,dict):raise OPayContractError('Order creation uncertain; owner review required')
    order=event.payload.get('order')
    expected={'reference':quote.reference,'account':quote.account_id,'amount_kobo':quote.amount_kobo,'order':order}
    from .opay_contract_m51a import ORDER as ORDER_PATTERN
    if event.payload!=expected or not isinstance(order,str) or not ORDER_PATTERN.fullmatch(order):raise OPayContractError('Order evidence mismatch')
    claim=DomainEvent.objects.filter(key='opay-order:sandbox:'+order,kind=ORDER).first()
    if not claim or claim.payload!=expected:raise OPayContractError('Order identity claim missing')
    return order


def _claim_order(row, quote, order):
    from cwic.services import record_event
    existing=_order(row,quote,allow_unbound=True)
    if existing is not None and existing!=order:
        raise OPayContractError('Conflicting provider order')
    payload={'reference':quote.reference,'account':quote.account_id,'amount_kobo':quote.amount_kobo,'order':order}
    # Existing unique outbox keys reject another account or quote claiming the same order.
    # Both claims are written under the receipt lock and enclosing transaction.
    record_event(key='opay-order:sandbox:'+order,kind=ORDER,payload=payload)
    record_event(key='opay-order-reference:'+quote.reference,kind=ORDER,payload=payload)


def _qr_image(text):
    # Existing ReportLab library; encode opaque provider text locally, never fetch a URL.
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    from reportlab.graphics import renderSVG
    from base64 import b64encode
    widget=QrCodeWidget(text,barWidth=220,barHeight=220)
    drawing=Drawing(220,220);drawing.add(widget)
    return 'data:image/svg+xml;base64,'+b64encode(renderSVG.drawToString(drawing).encode()).decode('ascii')


def subscription_terms(user, config=None):
    from .commercial_m01 import intro_eligible
    from .plan_rules056 import new_sale_price
    config=config or CampusBusinessSettings.current()
    receipts=list(CommerceReceiptM01.objects.filter(user=user,sandbox=True).exclude(
        provider='opay',payment__isnull=True).values_list('provider','state','expires_at'))
    basis=sandbox_subscription_basis(intro_eligible=intro_eligible(user),receipts=receipts,now=timezone.now())
    if basis is None:return None
    try:return basis,new_sale_price(config,'monthly',intro_eligible=basis=='intro')
    except ValueError:return None


def commercial_available(user):
    from .commerce_m01 import sandbox_allowed
    from .payment_control_r176 import allows
    return bool(sandbox_allowed(user) and not user.is_superuser and sandbox_configured(new=True)
                and allows('website') and allows('opay_sandbox'))


def start_commercial(user, identity, method):
    """Sandbox-only existing invoice checkout, without funding or publishing it."""
    from . import campaigns_r64 as svc
    from .campaign_checkout_r66 import _bound,intent
    from .remote_enforcement_m11_r36 import pending_required
    from django.utils.dateparse import parse_datetime
    from cwic.models import DomainEvent
    from cwic.services import record_event
    cred=credentials(new=True);target=callback_url()
    with transaction.atomic():
        user=StudentUser.objects.select_for_update().get(pk=user.pk)
        svc.lock()
        if not commercial_available(user) or pending_required(user,{'terms','privacy'}):
            raise OPayContractError('Commercial sandbox unavailable')
        c,invoice=_bound(identity,user)
        partner=svc.partner(user)
        if (not partner or partner.payload['state']!='approved' or c.payload['state']!='approved'
                or c.payload.get('published_at') or parse_datetime(c.payload['ends_at'])<=timezone.now()):
            raise OPayContractError('Approved unpaid invoice required')
        _,collected,returned=svc.funding(c.payload)
        if collected or returned or intent(identity) or DomainEvent.objects.filter(key='opay-commercial-campaign:'+identity).exists():
            raise OPayContractError('Existing funding or checkout; reconcile before another payment')
        quote=Quote('opay_'+uuid4().hex,invoice.payload['total_kobo'],str(user.pk),method)
        payload=commercial_binding(campaign=identity,invoice=invoice.pk,route=invoice.payload.get('route','direct'),
            account=user.pk,amount_kobo=quote.amount_kobo,reference=quote.reference)
        row=CommerceReceiptM01.objects.create(user=user,provider='opay',sandbox=True,reference=quote.reference,
            amount_kobo=quote.amount_kobo,state='initial')
        record_event(key='opay-reservation:'+quote.reference,kind=BINDING,payload=reservation_binding(quote,cred.merchant_id))
        record_event(key='opay-commercial-reference:'+quote.reference,kind=COMMERCIAL,payload=payload)
        record_event(key='opay-commercial-campaign:'+identity,kind=COMMERCIAL,payload=payload)
    return _create_reserved(cred,target,quote,row.pk,product_name='Campus Walk commercial sandbox')


def commercial_receipt(user,identity):
    from cwic.models import DomainEvent
    event=DomainEvent.objects.filter(key='opay-commercial-campaign:'+identity,kind=COMMERCIAL,payload__account=str(user.pk)).first()
    if not event:return None
    return CommerceReceiptM01.objects.filter(user=user,provider='opay',sandbox=True,payment__isnull=True,
        reference=event.payload['reference']).first()


def reconcile_commercial(user,identity):
    from .commerce_m01 import sandbox_allowed
    if not sandbox_allowed(user):raise OPayContractError('Sandbox account required')
    row=commercial_receipt(user,identity)
    if row is None:raise OPayContractError('Unknown commercial sandbox receipt')
    return reconcile(row.reference,user_id=user.pk)


def start(user, signed_quote, method):
    from .commercial_m01 import pending_checkout,competing_subscription
    from .remote_enforcement_m11_r36 import pending_required
    from cwic.subscription_rules055i import snapshot
    from cwic.services import record_event
    cred=credentials(new=True)
    target=callback_url()
    if not isinstance(signed_quote,dict) or signed_quote.get('account')!=str(user.pk) or signed_quote.get('promo') is not None:
        raise OPayContractError('Invalid quote or promotion unsupported in sandbox')
    CampusBusinessSettings.current()
    with transaction.atomic():
        user=StudentUser.objects.select_for_update().get(pk=user.pk)
        config=CampusBusinessSettings.objects.select_for_update().get(pk=1)
        terms=subscription_terms(user,config)
        if terms is None:raise OPayContractError('Existing sandbox period or unresolved receipt')
        basis,amount=terms
        if (not available(user,amount*100) or signed_quote.get('monthly')!=amount or signed_quote.get('basis')!=basis
                or snapshot(user,timezone.now())['state'] in ('lifetime','complimentary','sponsored')
                or pending_required(user,{'terms','privacy','subscription-refund'})
                or pending_checkout(user) or competing_subscription(user,provider='opay')):
            raise OPayContractError('Sandbox checkout unavailable; review current access and quote')
        quote=Quote('opay_'+uuid4().hex,amount*100,str(user.pk),method)
        payment=SubscriptionPayment.objects.create(user=user,plan='monthly',amount_ngn=amount,
                quoted_amount_ngn=amount,pricing_basis=basis,external_reference=quote.reference)
        row=CommerceReceiptM01.objects.create(user=user,payment=payment,provider='opay',sandbox=True,
                reference=quote.reference,amount_kobo=quote.amount_kobo,state='initial')
        record_event(key='opay-reservation:'+quote.reference,kind=BINDING,payload=reservation_binding(quote,cred.merchant_id))
    return _create_reserved(cred,target,quote,row.pk,product_name='Campus Walk Plus sandbox')

def _create_reserved(cred,target,quote,receipt_id,*,product_name):
    # No retry after uncertain network result, and no financial writes outside this reservation.
    status,instructions=SandboxClient(cred).create(quote,target,product_name=product_name)
    assert_order(status,quote,status.order_no)
    with transaction.atomic():
        row=_locked_reservation(quote.reference,user_id=quote.account_id,receipt_id=receipt_id)
        if _binding(row,cred)!=quote:raise OPayContractError('Reservation changed')
        _claim_order(row,quote,status.order_no)
        # A callback or manual lookup can have recovered the order while create
        # was in flight. Never overwrite an independently established result.
        if row.state in ('verified','review'):return {}
        if row.state not in ('initial','pending'):raise OPayContractError('Reservation changed')
        row.state='pending';row.save(update_fields=['state','checked_at'])
    if 'qr_text' in instructions:return {'qr_image':_qr_image(instructions['qr_text'])}
    return instructions


def reconcile(reference, *, user_id=None, signed=None, scheduled_receipt_id=None):
    if not isinstance(reference,str) or not OPAY_REFERENCE.fullmatch(reference):raise OPayContractError('Invalid OPay reference')
    cred=credentials()
    with transaction.atomic():
        row=_locked_reservation(reference,user_id=user_id,receipt_id=scheduled_receipt_id)
        if scheduled_receipt_id is not None:
            from .commerce_m01 import sandbox_allowed
            if signed is not None or not sandbox_allowed(row.user) or row.user.is_superuser:
                raise OPayContractError('Scheduled sandbox account unavailable')
            if row.state in ('verified','review'):return 'superseded' if row.state=='verified' else 'review'
        quote=_binding(row,cred);order=_order(row,quote,allow_unbound=True)
        if signed is not None and (signed.get('reference')!=reference or (order is not None and signed.get('transactionId')!=order)
                or signed.get('amount')!=str(quote.amount_kobo) or signed.get('currency')!='NGN'):
            raise OPayContractError('Callback identity mismatch')
        if row.state=='review':return 'review'
        # A signed adverse event freezes the sandbox receipt immediately; a later stale success cannot clear it.
        if order is not None and signed is not None and (signed.get('refunded') is True or signed.get('status') in ('FAIL','CLOSE')):
            from .commerce_m01 import record_sandbox_outcome
            record_sandbox_outcome(row,'review')
            return 'review'
        if row.state=='verified' and signed is not None and signed.get('status')=='SUCCESS' and signed.get('refunded') is False:
            return 'verified'
        last=row.payment.checkout_checked_at if row.payment_id else row.checked_at
        if signed is None and last and last>timezone.now()-INTERVAL:
            return 'verified' if row.state=='verified' else 'throttled'
        stamp=timezone.now()
        if row.payment_id:
            payment=row.payment;payment.checkout_checked_at=stamp;payment.save(update_fields=['checkout_checked_at'])
        else:
            CommerceReceiptM01.objects.filter(pk=row.pk).update(checked_at=stamp)
    client=SandboxClient(cred)
    status=client.status_by_reference(quote) if order is None else client.status(quote,order)
    recovered_order=recovery_order(status,quote,signed)
    verdict=sandbox_verdict(status,quote,recovered_order)
    if signed is not None:
        if signed.get('refunded') is True or signed.get('status') in ('FAIL','CLOSE'):
            verdict='review'
        elif verdict=='verified':corroborate_callback(signed,status,quote,recovered_order)
    if scheduled_receipt_id is not None:
        from .worker_run056y import checkpoint
        checkpoint()
    with transaction.atomic():
        row=_locked_reservation(quote.reference,user_id=quote.account_id,receipt_id=row.pk)
        if scheduled_receipt_id is not None:
            from .commerce_m01 import sandbox_allowed
            if not sandbox_allowed(row.user) or row.user.is_superuser:
                raise OPayContractError('Scheduled sandbox account changed')
        if _binding(row,cred)!=quote:raise OPayContractError('Reservation changed')
        current_order=_order(row,quote,allow_unbound=True)
        if current_order is not None and current_order!=recovered_order:raise OPayContractError('Reservation order changed')
        if order is not None and current_order!=order:raise OPayContractError('Reservation order missing')
        next_state=reconcile_transition(row.state,verdict,superseded=(row.payment.checkout_checked_at if row.payment_id else row.checked_at)!=stamp)
        if next_state=='superseded':return next_state
        # Independently bound adverse evidence must not be discarded merely because
        # another read started later. It only freezes review; it cannot post money.
        if row.state=='review':return 'review'
        _claim_order(row,quote,recovered_order)
        if row.state==next_state and row.state=='verified':return 'verified'
        from .commerce_m01 import record_sandbox_outcome
        record_sandbox_outcome(row,next_state)
    return next_state


def reconcile_for_user(user):
    from .commerce_m01 import sandbox_allowed
    if not sandbox_allowed(user):raise OPayContractError('Sandbox account required')
    rows=CommerceReceiptM01.objects.filter(user=user,provider='opay',sandbox=True,payment__isnull=False)
    row=rows.exclude(state='verified').order_by('pk').first() or rows.order_by('-pk').first()
    if row is None:return 'review'
    return reconcile(row.reference,user_id=user.pk)


def callback(raw):
    try:
        cred=credentials();signed=authenticated_callback(raw,cred.secret)
    except OPayContractError as exc:raise PermissionError('Invalid or unavailable sandbox callback') from exc
    return reconcile(signed['reference'],signed=signed)


def owner_status():
    from .payment_control_r176 import allows
    import os
    from .checkout_batch_m51a import _sandbox_ready
    configured=sandbox_configured()
    return {'sandbox_configured':configured,'new_sandbox_enabled':sandbox_configured(new=True) and allows('website') and allows('opay_sandbox'),
            'scheduled_readback_requested':os.environ.get('CW_OPAY_CHECKOUT_RECONCILE','0')=='1',
            'scheduled_sandbox_configured':_sandbox_ready(),
            'production_enabled':False,'recurring_enabled':False}


def owner_reconcile(actor, receipt_id):
    """Existing owner MFA-gated commerce action: read back only, no retry/debit.

    Receipt primary key is resolved on the server. Audit only local IDs and
    bounded outcomes, never provider credentials or raw provider responses.
    A review hold cannot be cleared by this operation.
    """
    from .business_m09 import owner, audit
    if type(receipt_id) is not int or not 0 < receipt_id < 2**63:
        raise OPayContractError('Invalid sandbox receipt ID')
    with transaction.atomic():
        owner(actor,lock=True)
        row=CommerceReceiptM01.objects.filter(pk=receipt_id,provider='opay',sandbox=True).first()
        if row is None:raise OPayContractError('Unknown sandbox receipt')
        audit('opay_sandbox_readback_requested',{'actor':str(actor.pk),'receipt':row.pk})
    try:
        result=reconcile(row.reference,user_id=row.user_id)
    except ValueError:
        audit('opay_sandbox_readback_result',{'actor':str(actor.pk),'receipt':row.pk,'outcome':'rejected'})
        raise
    audit('opay_sandbox_readback_result',{'actor':str(actor.pk),'receipt':row.pk,'outcome':result})
    return result
