"""Live one-time commercial order binding using the existing campaign intent.

The hard merchant contract gate is shared with subscriptions. Checkout status is
not a bank credit, provider fee statement, refund amount or delivery authority.
No new financial writer is introduced here.
"""
from uuid import uuid4
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent
from cwic.services import record_event
from .models import CommerceReceiptM01, StudentUser
from . import campaign_checkout_r66 as checkout
from . import campaigns_r64 as svc
from . import opay_live_m51a as live
from .opay_contract_m51a import OPayContractError, Quote, LiveClient, corroborate_callback
from .opay_checkout_rules_m51a import live_commercial_binding, recovery_order, sandbox_verdict, reconcile_transition


def available(actor):
    from .group_f_r75 import activation_ready, privacy_ready
    from .payment_control_r176 import allows
    from .platform_checkout_rules_m25c import verified_public_origin
    try:
        live.credentials(); live.callback_url()
    except ValueError:
        return False
    return bool(not settings.DEBUG and getattr(settings, 'CW_OPAY_LIVE_ENABLED', False)
        and getattr(settings, 'CW_M15_COMMERCIAL_POSTING_ENABLED', False)
        and activation_ready() and privacy_ready(actor) and allows('website')
        and verified_public_origin(getattr(settings, 'CAMPUS_WALK_PUBLIC_URL', ''))
        and actor.is_active and actor.email_verified and not actor.is_staff and not actor.is_superuser)


def is_opay_intent(row):
    return row is not None and row.payload.get('provider') == 'opay'


def _payload(c, invoice, quote, merchant):
    return live_commercial_binding(campaign=c.payload['identity'],invoice=invoice.pk,
        route=invoice.payload.get('route','direct'),account=c.payload['partner'],
        amount_kobo=invoice.payload['total_kobo'],quote=quote,merchant=merchant)


def _bound(identity, cred, *, user_id=None):
    """Caller holds existing campaign finance lock; no remote call here."""
    i = checkout.intent(identity)
    if not is_opay_intent(i): raise OPayContractError('No bound OPay commercial intent')
    p = i.payload
    c, invoice = checkout.billing(identity)
    q = Quote(p['reference'], p['amount_kobo'], p['account'], p['method'])
    if p != _payload(c, invoice, q, cred.merchant_id) or (user_id is not None and str(user_id) != q.account_id):
        raise OPayContractError('Commercial reservation identity mismatch')
    row = CommerceReceiptM01.objects.select_for_update().get(provider='opay', sandbox=False,
        reference=q.reference, user_id=q.account_id, amount_kobo=q.amount_kobo, payment__isnull=True)
    return row, q, p


def start(actor, identity, method):
    cred = live.credentials(); target = live.callback_url()
    if not available(actor): raise OPayContractError('Live commercial checkout unavailable')
    with transaction.atomic():
        actor = StudentUser.objects.select_for_update().get(pk=actor.pk)
        svc.lock(); c, invoice = checkout._bound(identity, actor)
        from .remote_enforcement_m11_r36 import pending_required
        from .commercial_availability_m27c import require_sale
        from .university_ad_pricing_m27a import require_sellable
        from .opay_checkout_m51a import commercial_receipt
        if not available(actor) or pending_required(actor, {'terms','privacy'}):
            raise OPayContractError('Current terms and live approval required')
        require_sale(c.payload['terms']['kind']); require_sellable(c.payload)
        partner = svc.partner(actor)
        if (not partner or partner.payload['state'] != 'approved' or c.payload['state'] != 'approved'
                or c.payload.get('published_at') or parse_datetime(c.payload['ends_at']) <= timezone.now()):
            raise OPayContractError('Approved unpaid invoice required')
        if c.payload['terms']['kind'] == 'employer':
            from .employer_publication_r74 import require_campaign
            from .recruitment_delivery_r74 import enabled
            if not enabled(): raise OPayContractError('Recruitment release not enabled')
            require_campaign(c.payload)
        _, collected, returned = svc.funding(c.payload)
        sandbox = commercial_receipt(actor, identity)
        if collected or returned or checkout.intent(identity) or (sandbox and sandbox.state != 'verified'):
            raise OPayContractError('Existing funding or checkout; reconcile first')
        q = Quote('opay_'+uuid4().hex, invoice.payload['total_kobo'], str(actor.pk), method)
        p = _payload(c, invoice, q, cred.merchant_id)
        # Same unique campaign intent as Paystack: competing provider cannot start.
        record_event(key='r66-campaign-checkout:'+identity, kind=checkout.INTENT, payload=p)
        CommerceReceiptM01.objects.create(user=actor, provider='opay', sandbox=False,
            reference=q.reference, amount_kobo=q.amount_kobo, state='initial')
    status, instructions = LiveClient(cred).create(q, target, product_name='Campus Walk commercial invoice')
    recovery_order(status, q)
    if status.status != 'PENDING' or status.voided: raise OPayContractError('Unexpected create state')
    with transaction.atomic():
        svc.lock(); row, current, binding = _bound(identity, cred, user_id=actor.pk)
        if (current,binding) != (q,p): raise OPayContractError('Reservation changed')
        live._claim(q,p,status.order_no)
        if row.state in ('review','verified'): return {}
        if row.state not in ('initial','pending'): raise OPayContractError('Reservation changed')
        row.state='pending'; row.save(update_fields=['state','checked_at'])
    if 'qr_text' in instructions:
        from .opay_checkout_m51a import _qr_image
        return {'qr_image':_qr_image(instructions['qr_text'])}
    return instructions


def reconcile(identity, *, actor=None, owner=False, authorize_commit=None, signed=None):
    cred = live.credentials()
    if actor is None and signed is None: raise PermissionError('Account or authenticated callback required')
    if actor is not None: checkout._bound(identity,actor,owner)
    with transaction.atomic():
        svc.lock(); row,q,p = _bound(identity,cred,user_id=actor.pk if actor is not None and not owner else None)
        order = live._order(q,p,allow_missing=True)
        if signed is not None and (signed.get('reference') != q.reference or signed.get('amount') != str(q.amount_kobo)
                or signed.get('currency') != 'NGN' or (order and signed.get('transactionId') != order)):
            raise OPayContractError('Callback identity mismatch')
        if row.state == 'review': return 'review'
        if signed is None and row.checked_at > timezone.now()-live.INTERVAL: return 'throttled'
        row.save(update_fields=['checked_at']); stamp=row.checked_at
    client=LiveClient(cred)
    status=client.status(q,order) if order else client.status_by_reference(q)
    recovered=recovery_order(status,q,signed)
    verdict=sandbox_verdict(status,q,recovered)
    if signed is not None:
        if signed.get('refunded') is True or signed.get('status') in ('FAIL','CLOSE'): verdict='review'
        elif verdict=='verified': corroborate_callback(signed,status,q,recovered)
    with transaction.atomic():
        if owner:
            if authorize_commit is None: raise PermissionError('Fresh owner authorization required')
            authorize_commit()
        svc.lock()
        if actor is not None: checkout._bound(identity,actor,owner)
        row,cq,cp=_bound(identity,cred,user_id=q.account_id)
        if (cq,cp)!=(q,p): raise OPayContractError('Reservation changed')
        bound_order=live._order(q,p,allow_missing=True)
        if bound_order is not None and bound_order!=recovered: raise OPayContractError('Conflicting provider order')
        state=reconcile_transition(row.state,verdict,superseded=row.checked_at!=stamp)
        if state=='superseded': return state
        live._claim(q,p,recovered)
        if state=='verified' and row.state!='verified':
            if verdict!='verified': raise OPayContractError('Independent successful readback required')
            record_event(key='opay-live-commercial-success:'+q.reference,kind=live.SUCCESS,
                         payload={**p,'order':recovered,'status':'SUCCESS','voided':False})
        row.state=state;row.save(update_fields=['state','checked_at'])
        if owner:
            from .business_m09 import audit
            audit('opay_live_commercial_readback',{'actor':str(actor.pk),'receipt':row.pk,'state':state})
        return state


def callback_identity(reference):
    rows=list(DomainEvent.objects.filter(kind=checkout.INTENT,payload__provider='opay',payload__reference=reference)[:2])
    if len(rows)>1: raise OPayContractError('Conflicting commercial reference')
    return rows[0].payload['campaign'] if rows else None
