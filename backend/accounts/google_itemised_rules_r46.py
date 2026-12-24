"""Evidence-reviewed cumulative NGN accounting for Google-remitted customer tax.

Each snapshot is a complete order-to-date total, not a guessed fee or tax rate.
Developer revenue is net of customer refunds, remitted taxes and service fees.
The owner must review actual itemised Google earnings and payout documents.
"""
from cwic.finance_math051 import earned_amount

FIELDS = ('gross_kobo', 'tax_kobo', 'fee_kobo', 'refund_kobo', 'refund_tax_kobo', 'fee_credit_kobo', 'net_kobo')


def snapshot(value):
    if type(value) is not dict or set(value) != set(FIELDS) or any(type(value[k]) is not int or not 0 <= value[k] <= 10**14 for k in FIELDS):
        raise ValueError('Exact cumulative NGN order, tax, fee and refund amounts required')
    g,t,f,r,rt,fc,n=(value[k] for k in FIELDS)
    if not (g>0 and 0<=t<=g and 0<=f<=g-t and 0<=r<=g and 0<=rt<=min(t,r) and r-rt<=g-t and 0<=fc<=f):
        raise ValueError('Google amount or adjustment exceeds original evidence')
    if not r and fc:raise ValueError('Fee refund credit requires customer refund evidence')
    if r==g and rt!=t:raise ValueError('Full customer refund must reverse all customer tax')
    if n!=g-t-f-r+rt+fc:raise ValueError('Google developer revenue does not reconcile to all reported components')
    return dict(value)


def transitions(previous, current):
    current=snapshot(current)
    if previous is None:return dict(current)
    previous=snapshot(previous)
    if any(current[k]!=previous[k] for k in ('gross_kobo','tax_kobo','fee_kobo')):
        raise ValueError('Original Google charge, tax and fee are immutable; rebills require separate review')
    if any(current[k]<previous[k] for k in ('refund_kobo','refund_tax_kobo','fee_credit_kobo')):
        raise ValueError('Stale or regressing Google refund evidence')
    changes={k:current[k]-previous[k] for k in FIELDS}
    if changes['refund_tax_kobo']>changes['refund_kobo']:
        raise ValueError('Tax refund increment exceeds customer refund increment')
    if not any(changes.values()):raise ValueError('Google cumulative settlement already posted')
    return changes


def retained(value):
    p=snapshot(value)
    return p['gross_kobo']-p['tax_kobo']-p['refund_kobo']+p['refund_tax_kobo']


def order_lines(previous,current,recognized_before,start,end,asof):
    """Return delta ledger lines and target cumulative earned tax-exclusive revenue."""
    delta=transitions(previous,current)
    if type(recognized_before) is not int or recognized_before<0 or recognized_before>(retained(previous) if previous else 0):
        raise ValueError('Invalid prior service recognition')
    g,t,f,r,rt,fc,n=(delta[k] for k in FIELDS)
    lines=[]
    def pair(debit,credit,amount):
        if amount<0:raise ValueError('Invalid posting amount')
        if amount:lines.extend([(debit,amount,0),(credit,0,amount)])
    pair('provider_clearing','deferred_revenue',g-t)
    # Customer tax passes through the liability account; its provider-reported
    # withholding/remittance clears it immediately, not an invented tax expense.
    pair('provider_clearing','tax_payable',t)
    pair('tax_payable','provider_clearing',t)
    pair('processing_expense','provider_clearing',f)
    # Reverse service revenue using the current service-period target. First
    # unwind previously recognized revenue if the retained consideration fell.
    target=earned_amount(retained(current),start,end,asof)
    if target<recognized_before:
        pair('subscription_revenue','deferred_revenue',recognized_before-target)
    pair('deferred_revenue','provider_clearing',r-rt)
    pair('provider_clearing','tax_payable',rt)
    pair('tax_payable','provider_clearing',rt)
    pair('provider_clearing','processing_expense',fc)
    if target>recognized_before:pair('deferred_revenue','subscription_revenue',target-recognized_before)
    if sum(d-c for a,d,c in lines if a=='provider_clearing')!=n:
        raise ValueError('Google clearing does not match the reported net increment')
    from cwic.policy import balanced_posting
    balanced_posting(lines)
    return lines,target,n


def bank_lines(net,actual):
    if type(net) is not int or type(actual) is not int or net!=actual:
        raise ValueError('Signed Google payout does not match exact order increments')
    if net>0:return [('bank',net,0),('provider_clearing',0,net)]
    if net<0:return [('provider_clearing',-net,0),('bank',0,-net)]
    return []
