"""Direct OPay Nigeria one-time payment contract, R278 checkpoint.

Sandbox transport only. No runtime route, settlement authority, production host,
mandate, or credential persistence is introduced by this module. An independent
status read is evidence, never authorization to post money or entitlement.
"""
import hashlib
import hmac
import json
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from .payment_guard034 import _unique_object, _invalid_constant

BASE = 'https://testapi.opaycheckout.com/api/v1/international/'
LIVE_BASE = 'https://liveapi.opaycheckout.com/api/v1/international/'
# Requires separately reviewed merchant contract, integrated tests and owner release authorization.
LIVE_CONTRACT_ACCEPTED = False
METHODS = {'transfer': 'BankTransfer', 'wallet': 'OpayWalletNgQR'}
STATUSES = frozenset({'INITIAL', 'PENDING', 'SUCCESS', 'FAIL', 'CLOSE'})
REF = re.compile(r'[A-Za-z0-9_-]{1,120}\Z')
ORDER = re.compile(r'[0-9]{1,64}\Z')


class OPayContractError(ValueError):
    """Redacted provider or validation failure; unresolved payment requires review."""


def _check(condition, message='OPay contract mismatch'):
    if not condition:
        raise OPayContractError(message)


def _match(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _json(raw):
    _check(isinstance(raw, bytes) and 0 < len(raw) <= 65536, 'Invalid response size')
    try:
        result = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    except (ValueError, UnicodeError, RecursionError):
        raise OPayContractError('Invalid JSON') from None
    _check(isinstance(result, dict))
    return result


def request_body(payload):
    # Public API signature instructions require alphabetically sorted JSON.
    return json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                      allow_nan=False).encode('utf-8')


def request_signature(body, secret):
    _check(isinstance(body, bytes) and isinstance(secret, str) and bool(secret))
    return hmac.new(secret.encode('utf-8'), body, hashlib.sha512).hexdigest()


@dataclass(frozen=True)
class Quote:
    reference: str
    amount_kobo: int
    account_id: str
    method: str

    def __post_init__(self):
        _check(_match(REF, self.reference) and _match(REF, self.account_id))
        _check(type(self.amount_kobo) is int and 0 < self.amount_kobo <= 10**12)
        _check(isinstance(self.method, str) and self.method in METHODS)


@dataclass(frozen=True)
class PaymentStatus:
    reference: str
    order_no: str
    amount_kobo: int
    status: str
    voided: bool


def parse_status(raw, quote, expected_order=None):
    obj = _json(raw)
    _check(obj.get('code') == '00000' and isinstance(obj.get('data'), dict), 'Provider did not confirm request')
    data = obj['data']
    amount = data.get('amount')
    _check(isinstance(amount, dict) and amount.get('currency') == 'NGN'
           and type(amount.get('total')) is int and amount['total'] == quote.amount_kobo)
    _check(data.get('reference') == quote.reference and _match(ORDER, data.get('orderNo')))
    if expected_order is not None:
        _check(_match(ORDER, expected_order) and data['orderNo'] == expected_order)
    _check(isinstance(data.get('status'), str) and data['status'] in STATUSES)
    _check(type(data.get('isVoided', False)) is bool)
    return PaymentStatus(quote.reference, data['orderNo'], quote.amount_kobo,
                         data['status'], data.get('isVoided', False))


def _https_callback(url):
    _check(isinstance(url, str) and len(url) <= 2048 and not any(ord(c)<33 for c in url))
    try:
        p = urlsplit(url)
        _check(p.scheme == 'https' and bool(p.hostname) and not p.username and not p.password
               and not p.fragment and p.port in (None, 443))
    except ValueError:
        raise OPayContractError('Invalid callback URL') from None
    return url


def create_payload(quote, callback_url, *, product_name):
    _check(isinstance(product_name, str) and 0 < len(product_name) <= 100)
    return {'amount': {'currency': 'NGN', 'total': quote.amount_kobo},
            'callbackUrl': _https_callback(callback_url), 'country': 'NG',
            'payMethod': METHODS[quote.method], 'product': {'name': product_name},
            'reference': quote.reference, 'userInfo': {'userId': quote.account_id}}


def payment_instructions(raw, quote):
    status = parse_status(raw, quote)
    _check(status.status == 'PENDING' and not status.voided)
    action = _json(raw)['data'].get('nextAction')
    _check(isinstance(action, dict))
    if quote.method == 'transfer':
        _check(action.get('actionType') == 'TRANSFER_ACCOUNT')
        account = action.get('transferAccountNumber'); bank = action.get('transferBankName')
        expiry = action.get('expiredTimestamp')
        _check(_match(re.compile(r'[0-9]{10}\Z'), account) and isinstance(bank, str)
               and 0 < len(bank) <= 120 and bank.isprintable())
        if _match(re.compile(r'[0-9]{1,12}\Z'), expiry):
            expiry = int(expiry)
        _check(type(expiry) is int and 0 < expiry < 10**12)
        return status, {'bank': bank, 'account_number': account, 'expires_at': expiry}
    _check(action.get('actionType') == 'SCAN_QR_CODE')
    qr = action.get('qrCode')
    _check(isinstance(qr, str) and 0 < len(qr) <= 2048 and qr.isprintable())
    # QR content is opaque text to encode locally, never a URL to fetch or open.
    return status, {'qr_text': qr}


def callback_message(payload):
    # Exact canonical non-JSON format in OPay callback-signature.html.
    _check(isinstance(payload, dict))
    names = ('amount', 'currency', 'reference', 'status', 'timestamp', 'token', 'transactionId')
    for key in names:
        value = payload.get(key)
        _check(isinstance(value, str) and len(value) <= 120 and
               all(32 <= ord(c) <= 126 and c not in '\\"' for c in value))
    _check(type(payload.get('refunded')) is bool)
    _check(_match(REF, payload['reference']) and _match(ORDER, payload['transactionId']))
    _check(_match(re.compile(r'[0-9]{1,15}\Z'), payload['amount']) and int(payload['amount']) > 0)
    _check(payload['currency'] == 'NGN' and payload['status'] in STATUSES and bool(payload['timestamp']))
    return ('{Amount:"%s",Currency:"%s",Reference:"%s",Refunded:%s,Status:"%s",Timestamp:"%s",Token:"%s",TransactionID:"%s"}' %
            (payload['amount'], payload['currency'], payload['reference'], 't' if payload['refunded'] else 'f',
             payload['status'], payload['timestamp'], payload['token'], payload['transactionId'])).encode('ascii')


def authenticated_callback(raw, secret):
    envelope = _json(raw)
    _check(envelope.get('type') == 'transaction-status')
    signature = envelope.get('sha512')
    _check(_match(re.compile(r'[0-9a-fA-F]{128}\Z'), signature) and isinstance(secret, str) and bool(secret))
    payload = envelope.get('payload')
    message = callback_message(payload)
    expected = hmac.new(secret.encode('utf-8'), message, hashlib.sha3_512).hexdigest()
    _check(hmac.compare_digest(expected, signature.lower()), 'Invalid callback signature')
    # Only the signed fields may be consumed. Fee, country and channel are not signed.
    return {key: payload[key] for key in ('amount', 'currency', 'reference', 'status', 'timestamp', 'token', 'transactionId', 'refunded')}


def corroborate_callback(signed, status, quote, expected_order):
    """Only an exact independently queried status for an existing order corroborates success.

    Caller must bind the quote, order, provider, account and environment to a locked
    local reservation before invoking any future financial writer.
    """
    _check(isinstance(status, PaymentStatus) and _match(ORDER, expected_order))
    _check(signed.get('reference') == status.reference == quote.reference
           and signed.get('transactionId') == status.order_no == expected_order
           and signed.get('amount') == str(status.amount_kobo) == str(quote.amount_kobo)
           and signed.get('currency') == 'NGN' and signed.get('status') == status.status == 'SUCCESS'
           and signed.get('refunded') is False and status.voided is False)
    return status


@dataclass(frozen=True)
class SandboxCredentials:
    merchant_id: str = field(repr=False)
    secret: str = field(repr=False)
    enabled: bool = False

    def __post_init__(self):
        _check(self.enabled is True, 'OPay sandbox disabled')
        _check(_match(ORDER, self.merchant_id) and isinstance(self.secret, str)
               and 0 < len(self.secret) <= 512 and self.secret.isprintable(), 'OPay credentials unavailable')


class SandboxClient:
    """Explicit sandbox client, not wired to student checkout or finance in R278."""
    def __init__(self, credentials):
        _check(isinstance(credentials, SandboxCredentials), 'Sandbox configuration required')
        self._credentials = credentials

    _base = BASE

    def _post(self, path, payload):
        _check(path in ('payment/create', 'cashier/status'))
        import requests
        body = request_body(payload)
        headers = {'MerchantId': self._credentials.merchant_id, 'Authorization': 'Bearer '+request_signature(body, self._credentials.secret),
                   'Content-Type': 'application/json', 'Accept': 'application/json'}
        try:
            with requests.Session() as session:
                session.trust_env = False
                with session.post(self._base+path, data=body, headers=headers, timeout=(5, 15),
                                  allow_redirects=False, stream=True) as response:
                    _check(response.status_code == 200, 'OPay request unavailable')
                    chunks = bytearray()
                    for chunk in response.iter_content(4096):
                        chunks.extend(chunk)
                        _check(len(chunks) <= 65536, 'Invalid response size')
                    return bytes(chunks)
        except requests.RequestException:
            raise OPayContractError('OPay request unavailable') from None

    def create(self, quote, callback_url, *, product_name):
        raw = self._post('payment/create', create_payload(quote, callback_url, product_name=product_name))
        return payment_instructions(raw, quote)

    def status_by_reference(self, quote):
        """Recover an uncertain create using the same documented status request.

        The returned order is not trusted until the caller binds it to the
        original reservation and claims the unique order in a transaction.
        No create, retry charge or financial authorization occurs here.
        """
        raw = self._post('cashier/status', {'country': 'NG', 'reference': quote.reference})
        return parse_status(raw, quote)

    def status(self, quote, expected_order):
        _check(_match(ORDER, expected_order))
        status = self.status_by_reference(quote)
        _check(status.order_no == expected_order, 'Provider order mismatch')
        return status


@dataclass(frozen=True)
class LiveCredentials:
    merchant_id: str = field(repr=False)
    secret: str = field(repr=False)

    def __post_init__(self):
        _check(LIVE_CONTRACT_ACCEPTED is True, 'OPay production contract not accepted')
        _check(_match(ORDER, self.merchant_id) and isinstance(self.secret, str)
               and 0 < len(self.secret) <= 512 and self.secret.isprintable(), 'OPay production credentials unavailable')


class LiveClient(SandboxClient):
    """Same documented one-time request shape; never fall back to sandbox credentials."""
    _base = LIVE_BASE

    def __init__(self, credentials):
        _check(LIVE_CONTRACT_ACCEPTED is True and isinstance(credentials, LiveCredentials), 'OPay production disabled')
        self._credentials = credentials

    def _post(self, path, payload):
        _check(LIVE_CONTRACT_ACCEPTED is True, 'OPay production disabled')
        return super()._post(path, payload)
