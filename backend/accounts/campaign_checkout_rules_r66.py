"""Pure provider receipt validation for commercial invoices, not subscriptions."""
from datetime import datetime
import hashlib
import re


def email_digest(email):
    if not isinstance(email,str) or not email.strip():raise ValueError('Email required')
    return hashlib.sha256(email.strip().casefold().encode()).hexdigest()


def receipt(data,reference,amount,expected_email,created,now):
    if not isinstance(reference,str) or not re.fullmatch(r'cwc_[a-f0-9]{32}',reference):raise ValueError('Invalid commercial reference')
    if not isinstance(data,dict) or data.get('domain')!='live' or data.get('status')!='success' or data.get('currency')!='NGN' or data.get('reference')!=reference or type(data.get('amount')) is not int or data['amount']!=amount or type(amount) is not int or amount<=0:raise ValueError('Exact live receipt required')
    customer=data.get('customer');fee=data.get('fees');ident=data.get('id')
    if not isinstance(customer,dict) or email_digest(customer.get('email'))!=expected_email or type(fee) is not int or not 0<=fee<amount or type(ident) is not int or ident<=0:raise ValueError('Provider customer, fee or identity mismatch')
    raw=data.get('paid_at')
    if not isinstance(raw,str):raise ValueError('Paid date required')
    paid=datetime.fromisoformat(raw.replace('Z','+00:00'))
    # Provider timestamps can omit subsecond precision; do not accept an earlier second.
    if paid.utcoffset() is None or created.utcoffset() is None or now.utcoffset() is None or not created.replace(microsecond=0)<=paid<=now:raise ValueError('Invalid paid chronology')
    return {'reference':reference,'provider_id':ident,'gross_kobo':amount,'fee_kobo':fee,'paid_at':paid.isoformat()}
