"""Strict network-free evidence contracts for cumulative M01 recovery.
No payment, account grant or financial write is authorized by these helpers alone.
"""
import hashlib
import re
from datetime import timedelta
from .commerce_rules_m01 import parse_google, token_digest
from .paystack_live_rules_m01 import code, aware


def invoice_candidates(subscription, *, amount_kobo=100000):
    if type(amount_kobo) is not int or amount_kobo<=0:raise ValueError('Verified invoice amount required')
    rows=subscription.get('invoices', [])
    if not isinstance(rows,list) or len(rows)>500:raise ValueError('Invoice history needs bounded review')
    recent=subscription.get('most_recent_invoice')
    if recent is not None:
        if not isinstance(recent,dict):raise ValueError('Invalid latest invoice')
        rows=[*rows,recent]
    found={}
    for row in rows:
        if not isinstance(row,dict):raise ValueError('Invalid invoice evidence')
        if type(row.get('paid')) not in (bool,int) or row.get('paid') not in (True,1):continue
        if row.get('domain')!='live' or type(row.get('amount')) is not int or row['amount']!=amount_kobo:raise ValueError('Unexpected paid invoice amount or mode')
        ident=code(row.get('invoice_code'),'INV');tx=row.get('transaction')
        if type(tx) is not int or not 0<tx<2**64:raise ValueError('Invoice transaction missing')
        if ident in found and found[ident]['transaction']!=tx:raise ValueError('Conflicting invoice evidence')
        found[ident]=row
    # Transaction IDs are not chronological proof; provider date when present.
    return sorted(found.values(),key=lambda row:(row.get('period_start') or row.get('createdAt') or '',row['invoice_code']))


def matched_invoice(subscription,invoice,tx_id,*,amount_kobo=100000):
    rows=invoice_candidates(subscription,amount_kobo=amount_kobo)
    matched=[r for r in rows if r['invoice_code']==invoice and r['transaction']==tx_id]
    if len(matched)!=1 or sum(r['transaction']==tx_id for r in rows)!=1:raise ValueError('Invoice not independently matched')
    return matched[0]


def contiguous_invoice(*,paid,earliest,now,paid_until,previous_end):
    # Historical processing is safe only for an unchanged contiguous funded period.
    return bool(previous_end and paid_until==previous_end and earliest and previous_end>=earliest and paid>=earliest-timedelta(hours=24) and abs((paid-previous_end).total_seconds())<=86400 and paid<=now+timedelta(minutes=5))


def predecessor_snapshot(data,binding,new_digest,old_token,*,now):
    if token_digest(old_token)==new_digest:raise ValueError('Self-linked purchase')
    result=parse_google(data,binding,intro_allowed=True,now=now)
    if result['test']:raise ValueError('Sandbox predecessor cannot establish live identity')
    return result


def case_identity(provider,kind,identity,reference=''):
    if provider not in ('google','paystack','bank','installer','opay'):raise ValueError('Unsupported case provider')
    if not isinstance(kind,str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,39}',kind):raise ValueError('Invalid case type')
    if not isinstance(identity,str) or not 1<=len(identity)<=2048:raise ValueError('Invalid case identity')
    if not isinstance(reference,str) or (reference and not re.fullmatch(r'[A-Za-z0-9_.=\-]{1,120}',reference)):raise ValueError('Invalid reference')
    digest=hashlib.sha256(identity.encode()).hexdigest()
    key=hashlib.sha256(f'{provider}:{kind}:{digest}:{reference}'.encode()).hexdigest()
    return key,digest


def next_cursor(value,previous):
    if value is None or value=='':return ''
    if not isinstance(value,str) or len(value)>2048 or value==previous or any(ord(c)<33 or ord(c)>126 for c in value):raise ValueError('Invalid provider pagination token')
    return value


def switching_state(*,active,uncertain,open_reservation,settled_conflict):
    if settled_conflict:return 'review_conflict'
    if uncertain:return 'review_provider'
    if open_reservation:return 'await_purchase'
    if active:return 'wait_paid_period'
    return 'eligible'


def settlement_total(allocations,bank_amount):
    if type(bank_amount) is not int or bank_amount<=0 or not isinstance(allocations,list) or not 1<=len(allocations)<=500:raise ValueError('Positive bank credit and bounded allocations required')
    ids=set();total=0
    for ident,net in allocations:
        if type(ident) is not int or ident<=0 or ident in ids or type(net) is not int or net<=0:raise ValueError('Invalid or duplicate allocation')
        ids.add(ident);total+=net
    if total!=bank_amount:raise ValueError('Allocations do not match actual bank credit')
    return total


def verify_bank_result(result,account_number,expected_name):
    import hmac,unicodedata
    def normalized(value):
        if not isinstance(value,str) or not 2<=len(value.strip())<=160 or any(ord(c)<32 for c in value):raise ValueError('Bank beneficiary name required')
        return ' '.join(unicodedata.normalize('NFKC',value).casefold().split()).encode()
    if not isinstance(result,dict) or result.get('account_number')!=account_number or not hmac.compare_digest(normalized(result.get('account_name')),normalized(expected_name)):raise ValueError('Independent bank result does not match reviewed beneficiary')
    return True
