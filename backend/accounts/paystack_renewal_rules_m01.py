"""Validate signed invoice data against independently fetched sandbox evidence."""
import re
from datetime import datetime
from .commerce_rules_m01 import valid_plan
from .payment_guard034 import receipt_matches


def invoice_reference(data, amount_kobo=100000):
    if not isinstance(data,dict) or data.get('status')!='success' or data.get('paid') is not True or data.get('domain')!='test':raise ValueError('No successful test invoice')
    invoice=data.get('invoice_code');subscription=data.get('subscription');tx=data.get('transaction')
    if not isinstance(invoice,str) or not re.fullmatch(r'INV_[A-Za-z0-9]+',invoice) or not isinstance(subscription,dict) or not isinstance(tx,dict):raise ValueError('Invalid invoice identity')
    code=subscription.get('subscription_code');ref=tx.get('reference')
    if not isinstance(code,str) or not re.fullmatch(r'SUB_[A-Za-z0-9]+',code) or not isinstance(ref,str) or not re.fullmatch(r'[A-Za-z0-9_.=\-]{1,120}',ref):raise ValueError('Invalid subscription reference')
    if type(data.get('amount')) is not int or data['amount']<=0 or (amount_kobo is not None and data['amount']!=amount_kobo):raise ValueError('Unexpected renewal amount')
    return code,ref,invoice


def verify_invoice(data,subscription,receipt,*,email,plan_code,expected_code,amount_kobo=100000):
    code,ref,invoice=invoice_reference(data,amount_kobo)
    if code!=expected_code or not isinstance(subscription,dict) or subscription.get('subscription_code')!=code or subscription.get('domain')!='test' or not valid_plan(subscription.get('plan'),code=plan_code,amount=amount_kobo):raise ValueError('Subscription mismatch')
    customer=subscription.get('customer')
    if not isinstance(customer,dict) or not isinstance(customer.get('email'),str) or customer['email'].casefold()!=email.casefold():raise ValueError('Customer mismatch')
    if not isinstance(receipt,dict) or receipt.get('domain')!='test' or not receipt_matches(receipt,ref,amount_kobo,email):raise ValueError('Transaction mismatch')
    tx_customer=receipt.get('customer') or {}
    if not isinstance(customer.get('customer_code'),str) or not customer['customer_code'] or tx_customer.get('customer_code')!=customer['customer_code']:raise ValueError('Customer identity mismatch')
    # Date fields are evidence only, never used to grant a real entitlement.
    def date(k):
        raw=data.get(k)
        if not isinstance(raw,str):raise ValueError('Missing invoice date')
        dt=datetime.fromisoformat(raw.replace('Z','+00:00'))
        if dt.tzinfo is None:raise ValueError('Invalid invoice date')
        return dt
    start,end=date('period_start'),date('period_end')
    if not 27 <= (end-start).total_seconds()/86400 <= 32:raise ValueError('Invalid monthly interval')
    return {'reference':ref,'invoice':invoice,'end':end}
