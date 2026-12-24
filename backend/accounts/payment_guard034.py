"""Pure validation of provider-verified receipts and signed webhook envelopes."""
import hashlib
import hmac
import json
import re

REFERENCE = re.compile(r'cw_[a-f0-9]{32}\Z')
OPAY_REFERENCE = re.compile(r'opay_[a-f0-9]{32}\Z')

def is_opay_reference(reference):
    return isinstance(reference, str) and reference.startswith('opay_')

def receipt_matches(data, reference, amount_kobo, email):
    if (type(amount_kobo) is not int or amount_kobo <= 0 or not isinstance(reference, str)
            or not reference or is_opay_reference(reference) or not isinstance(email, str) or not email.strip()
            or not isinstance(data, dict) or not isinstance(data.get('customer'), dict)):
        return False
    amount = data.get('amount')
    customer_email = data['customer'].get('email')
    return (data.get('status') == 'success' and data.get('reference') == reference
            and data.get('currency') == 'NGN' and type(amount) is int
            and amount == amount_kobo and isinstance(customer_email, str)
            and customer_email.casefold() == email.casefold())

def webhook_reference(body, signature, secret):
    if (not isinstance(secret, str) or not secret or not isinstance(body, bytes) or len(body) > 32768
            or not isinstance(signature, str) or not re.fullmatch(r'[0-9a-f]{128}', signature)):
        raise PermissionError('Invalid signature or size')
    expected = hmac.new(secret.encode(), body, hashlib.sha512).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise PermissionError('Invalid signature')
    try:
        payload = json.loads(body, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    except (ValueError, UnicodeError) as exc:
        raise ValueError('Invalid webhook JSON') from exc
    if not isinstance(payload, dict):
        raise ValueError('Invalid envelope')
    if payload.get('event') != 'charge.success':
        return None
    data = payload.get('data')
    ref = data.get('reference') if isinstance(data, dict) else None
    if not isinstance(ref, str):
        raise ValueError('Invalid reference')
    # Ignore non-Campus-Walk events from the same merchant account.
    return ref if REFERENCE.fullmatch(ref) else None


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate webhook field')
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError('Invalid JSON constant')


def checkout_witness(payment):
    """Immutable quote/account witness for a provider read outside the DB lock."""
    return (payment.pk, payment.user_id, payment.user.email, payment.external_reference,
            payment.plan, payment.amount_ngn, payment.quoted_amount_ngn, payment.pricing_basis)


def require_checkout_witness(payment, expected):
    if checkout_witness(payment) != expected:
        raise ValueError('Checkout identity changed during provider verification')


def historical_paystack_id(data, reference, amount_kobo, email):
    """An independently fetched live receipt, never a guessed historic ID."""
    if not receipt_matches(data, reference, amount_kobo, email) or data.get('domain')!='live':
        raise ValueError('Historical provider identity requires review')
    ident=data.get('id')
    if type(ident) is not int or not 0<ident<10**30:
        raise ValueError('Historical provider ID unavailable')
    return ident


def historical_receipt_witness(row):
    p=row.payment
    if (row.provider!='paystack' or row.sandbox or row.state!='verified' or not p
            or not p.verified or not p.verified_at or row.user_id!=p.user_id
            or row.reference!=p.external_reference or row.amount_kobo!=p.amount_ngn*100
            or type(row.amount_kobo) is not int or row.amount_kobo<=0):
        raise ValueError('Historical local receipt requires review')
    return (row.pk,row.user_id,row.reference,row.amount_kobo,row.state,row.checked_at,
            checkout_witness(p),p.verified_at,p.service_starts_at,p.service_ends_at)


def historical_payment_witness(payment, receipt=None):
    if (not payment.verified or not payment.verified_at or payment.plan not in ('monthly','quarterly')
            or type(payment.amount_ngn) is not int or payment.amount_ngn<=0
            or not isinstance(payment.external_reference,str) or not payment.external_reference
            or not payment.user.email):
        raise ValueError('Historical payment requires review')
    if receipt is not None:
        if receipt.payment_id!=payment.pk:
            raise ValueError('Historical receipt payment mismatch')
        receipt_witness=historical_receipt_witness(receipt)
    else:
        receipt_witness=None
    return (checkout_witness(payment),payment.verified_at,payment.service_starts_at,
            payment.service_ends_at,receipt_witness)
