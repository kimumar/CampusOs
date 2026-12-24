from decimal import Decimal
from datetime import timezone

def kobo(value):
    n=Decimal(str(value))*100
    if not n.is_finite() or n<0 or n!=n.to_integral_value():raise ValueError('Invalid currency precision')
    return int(n)

def _us(td):return (td.days*86400+td.seconds)*1000000+td.microseconds

def earned_amount(amount,start,end,asof):
    if type(amount) is not int or amount<0 or any(x.tzinfo is None or x.utcoffset() is None for x in (start,end,asof)):raise ValueError('Invalid recognition inputs')
    start,end,asof=(x.astimezone(timezone.utc) for x in (start,end,asof))
    duration=_us(end-start)
    if duration<=0:raise ValueError('Invalid service interval')
    elapsed=max(0,min(duration,_us(asof-start)))
    return amount*elapsed//duration
