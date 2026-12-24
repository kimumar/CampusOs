"""Provider-only commissioning gates, independent of Django."""
from urllib.parse import urlsplit
from .payment_guard034 import receipt_matches, REFERENCE, is_opay_reference


def checkout_url(value):
    if not isinstance(value,str) or len(value)>2048 or any(ord(c)<33 or ord(c)==127 for c in value) or '\\' in value:return False
    try:
        p=urlsplit(value)
        return p.scheme=='https' and p.netloc=='checkout.paystack.com' and p.path.startswith('/') and not p.path.startswith('//') and not p.fragment
    except ValueError:return False


def confirmed_receipt(data,reference,amount,email,*,require_live):
    if not receipt_matches(data,reference,amount,email):return False
    if require_live:
        return bool(REFERENCE.fullmatch(reference) and data.get('domain')=='live' and type(data.get('id')) is int and data['id']>0)
    return True


def activation_allowed(*,provider_only,provider_confirmed,reference,quoted_amount):
    if is_opay_reference(reference):return False
    if not provider_only:return True
    return bool(provider_confirmed is True and isinstance(reference,str) and REFERENCE.fullmatch(reference) and type(quoted_amount) is int and quoted_amount>0)
