"""Shared deterministic policy primitives. No persistence or network side effects."""
from calendar import monthrange
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from urllib.parse import urlsplit

def add_months(date, months):
    if date.tzinfo is None or date.utcoffset() is None or type(months) is not int:
        raise ValueError('Aware date and integer months required')
    year, month = divmod(date.year*12+date.month-1+months,12)
    return date.replace(year=year,month=month+1,day=min(date.day,monthrange(year,month+1)[1]))

def round_kobo(value):
    if value < 0: raise ValueError('Expected nonnegative reward')
    return (2*value.numerator+value.denominator)//(2*value.denominator)

def extended_reward(first_paid, start, end, plan):
    """Prorate eligible service days within each purchased calendar-month tranche.
    Start/end are the authoritative non-overlapping paid service interval, UTC.
    Round the payment's total once. Caller must persist unique payment ID and interval.
    """
    dates=(first_paid,start,end)
    if any(not isinstance(d,datetime) or d.tzinfo is None or d.utcoffset() is None for d in dates):
        raise ValueError('Aware timestamps required')
    first_paid,start,end=(d.astimezone(timezone.utc) for d in dates)
    months={'monthly':1,'quarterly':3}.get(plan)
    if not months or start < first_paid or end != add_months(start,months):
        raise ValueError('Invalid paid service interval')
    expiry=add_months(first_paid,6)
    per_month=Fraction(20000 if months==1 else 50000, months)
    def micros(delta): return (delta.days*86400+delta.seconds)*1000000+delta.microseconds
    reward=Fraction(0)
    for i in range(months):
        a,b=add_months(start,i),add_months(start,i+1)
        if min(b,expiry)>a:
            reward += per_month * Fraction(micros(min(b,expiry)-a),micros(b-a))
    return round_kobo(reward)


def capped_reward(first_paid, start, end, plan, *, previously_earned_kobo):
    if type(previously_earned_kobo) is not int or previously_earned_kobo<0: raise ValueError('Invalid prior earned amount')
    return min(extended_reward(first_paid,start,end,plan),max(0,120000-previously_earned_kobo))
