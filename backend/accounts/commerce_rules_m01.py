"""Pure commerce boundary rules; money is represented in integer kobo."""
import hashlib
import hmac
from datetime import datetime
from .pricing_m09_r30 import standard_paid_amount

REWARDS = (5000, 20000, 20000, 20000)
PRODUCT = 'campus_walk_plus'
BASE_PLAN = 'monthly'
INTRO_OFFER = 'first-month-intro'
PACKAGE = 'com.example.campusos_mobile'  # Existing application ID, not a new app.


def reward_kobo(period, amount, *, live, eligible, partner):
    if not live or not eligible or partner or type(period) is not int or type(amount) is not int:
        return 0
    if not 1 <= period <= 4 or not standard_paid_amount(amount, intro=period == 1):
        return 0
    return REWARDS[period - 1]


def account_binding(secret, account):
    return hmac.new(secret.encode(), ('campuswalk-play-v1:' + str(account)).encode(), hashlib.sha256).hexdigest()


def parse_google(data, binding, *, intro_allowed, now, promotion_offer=None):
    """Validate provider-fetched V2 record, never client prices or expiry."""
    if not isinstance(data, dict): raise ValueError('Invalid purchase')
    ids = data.get('externalAccountIdentifiers') or {}
    actual = ids.get('obfuscatedExternalAccountId', '') if isinstance(ids, dict) else ''
    if not isinstance(actual, str) or not hmac.compare_digest(actual, binding):
        raise ValueError('Account binding mismatch')
    lines = data.get('lineItems')
    if not isinstance(lines, list) or len(lines) != 1 or not isinstance(lines[0], dict):
        raise ValueError('Unsupported subscription line items')
    line = lines[0]; offer = line.get('offerDetails') or {}
    if not isinstance(offer,dict):raise ValueError('Invalid offer details')
    if line.get('productId') != PRODUCT or offer.get('basePlanId') != BASE_PLAN:
        raise ValueError('Unexpected product or base plan')
    offer_id = offer.get('offerId')
    allowed=(None,'',INTRO_OFFER) if promotion_offer is None else (None,'',promotion_offer)
    if offer_id not in allowed or (offer_id == INTRO_OFFER and not intro_allowed):
        raise ValueError('Unexpected introductory offer')
    if not isinstance(line.get('autoRenewingPlan'), dict): raise ValueError('Unsupported billing type')
    expiry_raw=line.get('expiryTime')
    state = data.get('subscriptionState')
    if expiry_raw is None and state in ('SUBSCRIPTION_STATE_PENDING','SUBSCRIPTION_STATE_PENDING_PURCHASE_CANCELED'):expiry=None
    else:
        if not isinstance(expiry_raw,str):raise ValueError('Invalid expiry')
        expiry = datetime.fromisoformat(expiry_raw.replace('Z', '+00:00'))
        if expiry.tzinfo is None: raise ValueError('Missing timezone')
    if state not in {'SUBSCRIPTION_STATE_ACTIVE','SUBSCRIPTION_STATE_CANCELED','SUBSCRIPTION_STATE_IN_GRACE_PERIOD','SUBSCRIPTION_STATE_ON_HOLD','SUBSCRIPTION_STATE_PAUSED','SUBSCRIPTION_STATE_EXPIRED','SUBSCRIPTION_STATE_PENDING','SUBSCRIPTION_STATE_PENDING_PURCHASE_CANCELED'}:
        raise ValueError('Unknown subscription state')
    order = line.get('latestSuccessfulOrderId') or ''
    if not isinstance(order, str) or len(order)>120: raise ValueError('Invalid order ID')
    access = state in {'SUBSCRIPTION_STATE_ACTIVE','SUBSCRIPTION_STATE_CANCELED','SUBSCRIPTION_STATE_IN_GRACE_PERIOD'} and expiry is not None and expiry > now
    return {'test': isinstance(data.get('testPurchase'),dict), 'expiry': expiry, 'state': state, 'order': order,
            'intro': offer_id == INTRO_OFFER, 'access': access, 'ack': data.get('acknowledgementState') == 'ACKNOWLEDGEMENT_STATE_ACKNOWLEDGED'}


def valid_plan_identity(data, *, code):
    """Validate a monthly NGN plan identity without assuming its current price.

    A Paystack subscription can retain an older amount when a plan is updated with
    update_existing_subscriptions=False. The subscription's own amount is the
    historical charge authority; the nested plan amount is the current catalogue.
    """
    return (isinstance(data, dict) and data.get('plan_code') == code
            and type(data.get('amount')) is int and data['amount']>0
            and data.get('currency') == 'NGN' and data.get('interval') == 'monthly')


def valid_plan(data, *, code, amount=100000):
    return (valid_plan_identity(data, code=code) and type(data.get('amount')) is int
            and data['amount'] == amount)


def token_digest(token):
    if not isinstance(token, str) or not 1 <= len(token) <= 2048 or any(ord(c)<33 or ord(c)>126 for c in token):
        raise ValueError('Invalid purchase token')
    return hashlib.sha256(token.encode()).hexdigest()


def legacy_commission_allowed(rows, receipt_id, referrer_id, period, amount):
    """Both providers share one fixed schedule; prior booked rows count gross.
    Rows: (receipt, referrer, ordinal, kobo, policy_binding). No cap reset on refund.
    """
    if type(period) is not int or not 1<=period<=len(REWARDS) or amount!=REWARDS[period-1]:return False
    seen=set();receipts=set();total=0;replay=False
    for rid,ref,ordinal,kobo,binding in rows:
        if (binding is not None or ref!=referrer_id or type(ordinal) is not int
                or not 1<=ordinal<=len(REWARDS) or type(kobo) is not int
                or kobo!=REWARDS[ordinal-1] or ordinal in seen or rid in receipts):return False
        seen.add(ordinal);receipts.add(rid);total+=kobo
        if rid==receipt_id:
            if ordinal!=period or kobo!=amount:return False
            replay=True
    return total<=sum(REWARDS) if replay else period not in seen and total+amount<=sum(REWARDS)
