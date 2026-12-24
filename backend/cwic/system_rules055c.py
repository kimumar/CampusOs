"""Pure bounded validation for payout matching and explicit access periods."""
from datetime import timedelta

def payout_lines(debit,amounts):
    if type(debit) is not int or debit>=0 or not isinstance(amounts,list) or not 1<=len(amounts)<=500 or any(type(x) is not int or x<=0 for x in amounts) or sum(amounts)!=-debit:
        raise ValueError('Bank debit must exactly match positive recorded rewards')
    return [('payout_clearing',-debit,0),('bank',0,-debit)]

def period_ok(start,end,now):
    return all(x.tzinfo is not None and x.utcoffset() is not None for x in (start,end,now)) and start<end<=now and end-start<=timedelta(days=366)

def grant_allows(start,end,now,grant_start,grant_end,period_start,period_end):
    return period_ok(start,end,now) and grant_start<=now<grant_end and period_start<=start<end<=period_end

def budget_summary(spent,cap,elapsed,total):
    if any(type(x) is not int for x in (spent,cap,elapsed,total)) or spent<0 or cap<=0 or not 1<=elapsed<=total<=31:raise ValueError('Invalid budget inputs')
    return {'recorded_kobo':spent,'cap_kobo':cap,'remaining_kobo':cap-spent,'run_rate_projection_kobo':(spent*total+elapsed-1)//elapsed,'over_cap':spent>cap,'basis':'Recorded operating expenses only; projection is not an invoice or commitment'}
