"""Portable guards for sandbox order binding; no settlement authorization."""
import hashlib
from .payment_guard034 import OPAY_REFERENCE
from .opay_contract_m51a import Quote, ORDER, PaymentStatus, OPayContractError


def merchant_digest(merchant_id):
    if not isinstance(merchant_id,str) or not ORDER.fullmatch(merchant_id):
        raise OPayContractError('Invalid merchant identity')
    return hashlib.sha256(('opay:sandbox:'+merchant_id).encode()).hexdigest()


def bound_quote(binding, *, reference, account, amount_kobo, merchant):
    if not isinstance(binding,dict) or set(binding)!={'reference','account','amount_kobo','method','merchant','environment'}:
        raise OPayContractError('Invalid reservation binding')
    if (not isinstance(reference,str) or not OPAY_REFERENCE.fullmatch(reference)
            or binding['reference']!=reference or binding['account']!=str(account)
            or type(binding['amount_kobo']) is not int or binding['amount_kobo']!=amount_kobo
            or binding['merchant']!=merchant_digest(merchant) or binding['environment']!='sandbox'):
        raise OPayContractError('Reservation identity mismatch')
    return Quote(reference,amount_kobo,str(account),binding['method'])


def reservation_binding(quote, merchant):
    result={'reference':quote.reference,'account':quote.account_id,'amount_kobo':quote.amount_kobo,
            'method':quote.method,'merchant':merchant_digest(merchant),'environment':'sandbox'}
    bound_quote(result,reference=quote.reference,account=quote.account_id,amount_kobo=quote.amount_kobo,merchant=merchant)
    return result


def assert_order(status, quote, order):
    if (not isinstance(status,PaymentStatus) or not isinstance(order,str) or not ORDER.fullmatch(order)
            or status.reference!=quote.reference or status.order_no!=order or status.amount_kobo!=quote.amount_kobo):
        raise OPayContractError('Order identity mismatch')


def sandbox_verdict(status,quote,order):
    assert_order(status,quote,order)
    if status.voided or status.status in ('FAIL','CLOSE'):
        # Terminal failure and refund semantics are not yet merchant-certified.
        return 'review'
    if status.status=='SUCCESS':return 'verified'
    if status.status in ('INITIAL','PENDING'):return 'pending'
    raise OPayContractError('Unknown order status')


def recovery_order(status, quote, signed=None):
    """Validate independent lookup and optional callback before first order claim."""
    if not isinstance(status, PaymentStatus):
        raise OPayContractError('Invalid recovery status')
    assert_order(status, quote, status.order_no)
    if signed is not None and (not isinstance(signed, dict)
            or signed.get('reference') != quote.reference
            or signed.get('transactionId') != status.order_no
            or signed.get('amount') != str(quote.amount_kobo)
            or signed.get('currency') != 'NGN'):
        raise OPayContractError('Recovery callback identity mismatch')
    return status.order_no


def reconcile_transition(current, observed, *, superseded):
    """Order-bound adverse evidence is sticky, even when a read was superseded.

    Call only after validating the immutable reservation and provider order.
    Never regress a verified result to pending or clear a review hold.
    A stale non-adverse read has no authority to claim or change an order.
    """
    if current not in ('initial','pending','verified','review') or observed not in ('pending','verified','review') or type(superseded) is not bool:
        raise OPayContractError('Invalid reconciliation state')
    if current == 'review' or observed == 'review':
        return 'review'
    if superseded:
        return 'superseded'
    if current == 'verified' and observed == 'pending':
        return 'verified'
    return observed


def sandbox_subscription_basis(*, intro_eligible, receipts, now):
    """Manual renewal only after an exact verified sandbox period has expired.

    No real entitlement, introductory eligibility or payment authorization is
    derived from a sandbox receipt. Unknown legacy expiry fails closed.
    """
    if type(intro_eligible) is not bool:
        raise OPayContractError('Invalid introduction eligibility')
    for provider, state, expiry in receipts:
        if provider != 'opay' or state != 'verified' or expiry is None or expiry > now:
            return None
    return 'intro' if intro_eligible and not receipts else 'standard'


def commercial_binding(*, campaign, invoice, route, account, amount_kobo, reference):
    """Bind a sandbox charge to the existing signed commercial invoice."""
    if (not isinstance(campaign,str) or not 1<=len(campaign)<=120
            or type(invoice) is not int or invoice<=0 or route not in ('direct','m15')
            or not isinstance(reference,str) or not OPAY_REFERENCE.fullmatch(reference)
            or type(amount_kobo) is not int or not 0<amount_kobo<=10**12):
        raise OPayContractError('Invalid commercial invoice binding')
    return {'campaign':campaign,'invoice':invoice,'route':route,'account':str(account),
            'amount_kobo':amount_kobo,'reference':reference,'environment':'sandbox'}


def live_commercial_binding(*, campaign, invoice, route, account, amount_kobo, quote, merchant):
    """Immutable live quote; never infer fee, settlement or refund evidence."""
    if not isinstance(quote, Quote) or not isinstance(merchant,str) or not ORDER.fullmatch(merchant):
        raise OPayContractError('Invalid live merchant or quote')
    b=commercial_binding(campaign=campaign,invoice=invoice,route=route,account=account,
                         amount_kobo=amount_kobo,reference=quote.reference)
    if b['account']!=quote.account_id or b['amount_kobo']!=quote.amount_kobo:
        raise OPayContractError('Commercial quote identity mismatch')
    return {**b,'environment':'live','provider':'opay','method':quote.method,
            'merchant':hashlib.sha256(('opay:live:'+merchant).encode()).hexdigest()}


def non_subscription_order_binding(payload, *, reference, account, amount_kobo):
    """Only a distinct, immutable commercial/sponsor reservation can classify
    an unlinked live receipt as unrelated to subscription switching."""
    if not isinstance(reference,str) or not OPAY_REFERENCE.fullmatch(reference) or not isinstance(payload,dict) or payload.get('provider')!='opay' or payload.get('environment')!='live' or payload.get('reference')!=reference or type(payload.get('amount_kobo')) is not int or payload['amount_kobo']!=amount_kobo or 'payment' in payload:
        return False
    if 'campaign' in payload:
        return (payload.get('account')==str(account) and payload.get('route') in ('direct','m15')
                and type(payload.get('invoice')) is int and payload['invoice']>0 and bool(payload['campaign']))
    return (payload.get('operator')==str(account) and type(payload.get('agreement')) is int and payload['agreement']>0
            and type(payload.get('sponsor')) is int and payload['sponsor']>0 and payload.get('account')==f"sponsor-{payload['sponsor']}"
            and type(payload.get('invoice')) is int and payload['invoice']>0)
