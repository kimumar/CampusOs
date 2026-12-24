"""Strict, network-free renewal evidence validation for live NGN subscriptions."""
import re
from datetime import datetime, timedelta
from .commerce_rules_m01 import valid_plan_identity
from .payment_guard034 import receipt_matches


def code(value, prefix):
    if not isinstance(value, str) or not re.fullmatch(prefix+r'_[A-Za-z0-9]{1,96}',value):
        raise ValueError('Invalid provider identity')
    return value


def reference(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_.=\-]{1,120}',value):
        raise ValueError('Invalid transaction reference')
    return value


def aware(value):
    if not isinstance(value,str):raise ValueError('Missing provider timestamp')
    result=datetime.fromisoformat(value.replace('Z','+00:00'))
    if result.tzinfo is None or result.utcoffset() is None:raise ValueError('Provider timezone required')
    return result


def subscription_identity(data, *, expected_code, email, plan, amount_kobo=100000):
    if (not isinstance(data,dict) or data.get('domain')!='live'
            or data.get('subscription_code')!=code(expected_code,'SUB')
            or not valid_plan_identity(data.get('plan'),code=plan)):
        raise ValueError('Live subscription mismatch')
    actual=data.get('amount')
    if type(actual) is not int or actual<=0 or actual%100:
        raise ValueError('Live subscription amount is invalid')
    if amount_kobo is not None and (type(amount_kobo) is not int or amount_kobo<=0 or actual!=amount_kobo):
        raise ValueError('Live subscription amount mismatch')
    customer=data.get('customer')
    if not isinstance(customer,dict) or not isinstance(customer.get('email'),str) or customer['email'].casefold()!=email.casefold():raise ValueError('Customer mismatch')
    return code(customer.get('customer_code'),'CUS')


def invoice_signal(data, amount_kobo=100000):
    if type(amount_kobo) is not int or amount_kobo<=0 or not isinstance(data,dict) or data.get('domain')!='live' or data.get('paid') is not True or data.get('status')!='success' or type(data.get('amount')) is not int or data['amount']!=amount_kobo:raise ValueError('Successful live monthly invoice required')
    sub=data.get('subscription');tx=data.get('transaction')
    if not isinstance(sub,dict) or not isinstance(tx,dict):raise ValueError('Missing invoice identifiers')
    return code(data.get('invoice_code'),'INV'),code(sub.get('subscription_code'),'SUB'),reference(tx.get('reference'))


def renewal_evidence(subscription, tx, *, invoice, subscription_code, ref, email, plan, now, earliest, amount_kobo=100000):
    customer=subscription_identity(subscription,expected_code=subscription_code,email=email,plan=plan,amount_kobo=amount_kobo)
    if not isinstance(tx,dict) or tx.get('domain')!='live' or not receipt_matches(tx,ref,amount_kobo,email) or tx['customer'].get('customer_code')!=customer or type(tx.get('id')) is not int or tx['id']<=0:raise ValueError('Verified live payment required')
    # Fetch subscription independently; bind the transaction ID and invoice code.
    # Older out-of-order invoices require manual evidence review rather than guessing.
    from .commerce_closure_rules_m01 import matched_invoice
    matched_invoice(subscription,invoice,tx['id'],amount_kobo=amount_kobo)
    paid=aware(tx.get('paid_at'))
    if paid<earliest-timedelta(hours=24) or paid>now+timedelta(minutes=5):raise ValueError('Payment outside authorized renewal window')
    return paid


def can_create(*, active, verified, staff, expiry, now, paid_until, amount, plan_amount, intro_amount=None):
    # Legacy callers cannot accidentally treat the introductory price as a
    # recurring plan. Dynamic prices must be supplied explicitly by policy.
    if intro_amount is None:
        if plan_amount!=1000:return False
        intro_amount=300
    if type(plan_amount) is not int or type(intro_amount) is not int or not 0<intro_amount<=plan_amount:return False
    return bool(active and verified and not staff and expiry and expiry>now+timedelta(minutes=10) and expiry==paid_until and amount in (intro_amount*100,plan_amount*100) and plan_amount>0)


def verified_card_identity(data, *, ref, amount_kobo, email):
    """Verified Paystack reusable card, independent of bank/issuer marketing names.

    Supports eligible OPay-issued cards via Paystack only. Wallet, transfer and
    direct OPay receipts never establish a Paystack card mandate.
    """
    if (not isinstance(data,dict) or data.get('domain')!='live'
            or not receipt_matches(data,ref,amount_kobo,email)
            or type(data.get('id')) is not int or not 0<data['id']<10**30):
        raise ValueError('Independent live card receipt required')
    auth=data.get('authorization');customer=data.get('customer')
    if (not isinstance(auth,dict) or auth.get('reusable') is not True
            or auth.get('channel')!='card' or type(customer.get('id')) is not int
            or not 0<customer['id']<10**16):raise ValueError('Verified reusable card required')
    return customer['id'],code(customer.get('customer_code'),'CUS'),code(auth.get('authorization_code'),'AUTH')


def covered_month(*, service_start, service_end, paid_until, receipt_expiry, now):
    """A prior paid price is immutable; new recurring consent uses today's quote."""
    values=(service_start,service_end,paid_until,receipt_expiry,now)
    if any(not isinstance(x,datetime) or x.tzinfo is None or x.utcoffset() is None for x in values):return False
    return service_start<=now and service_end==paid_until==receipt_expiry and service_end>now+timedelta(minutes=10)


def consent_identity(*, customer_id, customer_code, authorization, starts_at):
    """Retain exact mandate binding without storing usable authorization secrets."""
    import hashlib
    if type(customer_id) is not int or not 0<customer_id<10**16 or not isinstance(starts_at,datetime) or starts_at.utcoffset() is None:
        raise ValueError('Invalid consent identity')
    digest=lambda value: hashlib.sha256(value.encode()).hexdigest()
    return {'customer_id':customer_id,'customer_code_sha256':digest(code(customer_code,'CUS')),
            'authorization_sha256':digest(code(authorization,'AUTH')),
            'starts_at':starts_at.isoformat()}


def readback_consent_matches(data, *, binding):
    from .provider_recovery_rules_m01 import start_time
    c=data.get('customer');a=data.get('authorization')
    if not isinstance(c,dict) or not isinstance(a,dict):return False
    try:
        expected_start=aware(binding['starts_at'])
        actual_start=start_time(data.get('start'))
        actual=consent_identity(customer_id=c.get('id'),customer_code=c.get('customer_code'),
          authorization=a.get('authorization_code'),starts_at=expected_start)
        return actual==binding and abs((actual_start-expected_start).total_seconds())<=1
    except (KeyError,ValueError,TypeError,OverflowError,OSError):return False


def lifecycle_signal(event,data):
    """Read-only hints from authenticated Paystack lifecycle webhooks.

    Documented events: https://paystack.com/docs/payments/subscriptions/.
    Do not infer payment success, cancellation or entitlement from a hint.
    """
    if event not in ('invoice.payment_failed','subscription.not_renew','subscription.disable'):return None
    if not isinstance(data,dict) or data.get('domain')!='live':raise ValueError('Live lifecycle hint required')
    if event=='invoice.payment_failed':
        sub=data.get('subscription')
        amount=data.get('amount')
        if not isinstance(sub,dict) or type(amount) is not int or amount<=0 or data.get('paid') is True:
            raise ValueError('Invalid failed-invoice hint')
        return code(sub.get('subscription_code'),'SUB'),code(data.get('invoice_code'),'INV'),amount
    return code(data.get('subscription_code'),'SUB'),None,None
