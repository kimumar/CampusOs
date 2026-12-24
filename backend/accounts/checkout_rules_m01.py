"""Pure fail-closed classification of server-fetched Paystack receipts."""
from .payment_guard034 import REFERENCE
from .provider_rules056 import confirmed_receipt


def classify_receipt(data, reference, amount_kobo, email, *, require_live):
    if not isinstance(reference, str) or not REFERENCE.fullmatch(reference):
        return 'review'
    if not isinstance(data, dict) or not isinstance(data.get('customer'), dict):
        return 'review'
    customer = data['customer'].get('email')
    if (data.get('reference') != reference or data.get('currency') != 'NGN'
            or type(amount_kobo) is not int or amount_kobo <= 0
            or type(data.get('amount')) is not int or data['amount'] != amount_kobo
            or not isinstance(email, str) or not isinstance(customer, str)
            or email.casefold() != customer.casefold()):
        return 'review'
    if require_live and (data.get('domain') != 'live' or type(data.get('id')) is not int or data['id'] <= 0):
        return 'review'
    state = data.get('status')
    if state == 'success':
        return 'settled' if confirmed_receipt(data, reference, amount_kobo, email, require_live=require_live) else 'review'
    # An abandoned checkout may still settle via an asynchronous channel. Never
    # infer non-payment from age, a timeout, or an abandoned browser session.
    if state == 'failed' and not data.get('paid_at') and not data.get('paidAt'):
        return 'retryable'
    if state in ('pending', 'ongoing', 'processing', 'queued', 'abandoned'):
        return 'unresolved'
    return 'review'
