"""Pure validation for Paystack late-invoice discovery; never credits a wallet."""
import re
from datetime import datetime

def matching_transaction_identity(row,*,customer_code,plan_code):
    if not isinstance(row,dict):return False
    customer=row.get('customer') if isinstance(row.get('customer'),dict) else {}
    plan=row.get('plan') if isinstance(row.get('plan'),dict) else {}
    return bool(row.get('domain')=='live' and row.get('status')=='success'
        and customer.get('customer_code')==customer_code and plan.get('plan_code')==plan_code
        and isinstance(row.get('reference'),str) and re.fullmatch(r'[A-Za-z0-9._-]{4,120}',row['reference']))


def transaction_candidate(row,*,customer_code,plan_code,amount_kobo):
    if not isinstance(row,dict):return False
    customer=row.get('customer') if isinstance(row.get('customer'),dict) else {}
    plan=row.get('plan') if isinstance(row.get('plan'),dict) else {}
    return bool(row.get('domain')=='live' and row.get('status')=='success'
        and row.get('currency','NGN')=='NGN' and type(row.get('amount')) is int and row['amount']==amount_kobo
        and customer.get('customer_code')==customer_code
        and plan.get('plan_code')==plan_code
        and isinstance(row.get('reference'),str) and re.fullmatch(r'[A-Za-z0-9._-]{4,120}',row['reference']))

def exact_subscription_invoice(detail,*,subscription_code,reference,amount_kobo,customer_code,plan_code):
    if not isinstance(detail,dict) or detail.get('domain')!='live' or detail.get('status')!='success':return None
    if detail.get('reference')!=reference or type(detail.get('amount')) is not int or detail['amount']!=amount_kobo:return None
    subscription=detail.get('subscription') if isinstance(detail.get('subscription'),dict) else {}
    customer=detail.get('customer') if isinstance(detail.get('customer'),dict) else {}
    plan=detail.get('plan') if isinstance(detail.get('plan'),dict) else {}
    if customer.get('customer_code')!=customer_code or plan.get('plan_code')!=plan_code:return None
    code=subscription.get('subscription_code') or detail.get('subscription_code')
    invoice=detail.get('invoice_code')
    if not invoice and isinstance(detail.get('invoice'),dict):invoice=detail['invoice'].get('invoice_code')
    if code!=subscription_code or not isinstance(invoice,str) or not re.fullmatch(r'[A-Za-z0-9._-]{4,120}',invoice):return None
    paid_at=detail.get('paid_at')
    if not isinstance(paid_at,str) or not paid_at:return None
    try: parsed=datetime.fromisoformat(paid_at.replace('Z','+00:00'))
    except ValueError:return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:return None
    if detail.get('currency','NGN')!='NGN':return None
    return {'invoice_code':invoice,'transaction_reference':reference,'amount_kobo':amount_kobo,'paid_at':paid_at}
