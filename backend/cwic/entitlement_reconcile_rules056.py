"""Read-only historical payment reconciliation; never grant/revoke access."""
from datetime import datetime


def tail_preview(paid_until, intervals):
    """Find an exact contiguous fully reversed tail, without reflowing paid periods.

    Input is the entire recorded verified history, sorted by service start. A
    result is evidence for owner review, NOT a recommended entitlement mutation.
    Unknown independent grants cannot be reconstructed from payment history.
    """
    def aware(value):
        return isinstance(value,datetime) and value.utcoffset() is not None
    if not intervals or not aware(paid_until):return {'state':'history_incomplete','boundary':None}
    previous=None
    for start,end,gross,reversed_amount in intervals:
        if (not aware(start) or not aware(end) or end<=start or
            type(gross) is not int or type(reversed_amount) is not int or not 0<=reversed_amount<=gross or gross<=0 or
            (previous is not None and start<previous)):
            return {'state':'history_incomplete','boundary':None}
        previous=end
    if previous!=paid_until:return {'state':'stored_boundary_differs','boundary':None}
    cursor=paid_until; count=0
    for start,end,gross,reversed_amount in reversed(intervals):
        if end!=cursor or reversed_amount!=gross:break
        cursor=start;count+=1
    if not count:return {'state':'no_fully_reversed_tail','boundary':None}
    return {'state':'fully_reversed_tail_for_review','boundary':cursor,'tail_count':count}



def refundable_tail_boundary(paid_until, intervals):
    """Return a provable fully reversed tail only; never invent independent grants.

    Previously removed future intervals can be ignored only when each is fully
    reversed and no interval crosses the stored entitlement boundary. The
    caller supplies independently verified payment and reversal evidence.
    """
    from .subscription_rules055i import aware_datetime
    if aware_datetime(paid_until) is None or not intervals:
        return None
    before=[]
    previous=None
    for start,end,gross,returned in intervals:
        if (aware_datetime(start) is None or aware_datetime(end) is None or end<=start
                or (previous is not None and start<previous)
                or type(gross) is not int or type(returned) is not int
                or not 0<=returned<=gross or gross<=0):
            return None
        previous=end
        if end<=paid_until:
            before.append((start,end,gross,returned))
        elif start<paid_until or returned!=gross:
            return None
    result=tail_preview(paid_until,before)
    return result['boundary'] if result['state']=='fully_reversed_tail_for_review' else None

def allocation_totals(gross, fee, net, deductions, payment_total, reversal_total):
    """Exact recorded allocation amounts; no assumption that evidence is complete."""
    values=(gross,fee,net,deductions,payment_total,reversal_total)
    if any(type(x) is not int or x<0 for x in values) or gross<=0:
        raise ValueError('Invalid settlement amount')
    return {'gross_balanced':gross==fee+net+deductions,
            'payment_total_matches':payment_total==gross,
            'deduction_total_matches':reversal_total==deductions,
            'payment_difference_kobo':gross-payment_total,
            'deduction_difference_kobo':deductions-reversal_total}


def direct_debit_evidence(amount, signed_bank, reversal_at, bank_at, lines):
    from datetime import timedelta
    if type(amount) is not int or amount<=0 or type(signed_bank) is not int:
        raise ValueError('Invalid debit amount')
    return {'amount_matches':signed_bank==-amount,
            'date_within_seven_days':abs(bank_at-reversal_at)<=timedelta(days=7),
            'journal_matches':sorted(lines)==sorted([('provider_clearing',amount,0),('bank',0,amount)])}


def expiry_before_refunded_period(projected, now, refunded_intervals, surviving_intervals=()):
    """Read-only cap: a fully reversed recorded service period cannot grant access.

    Later renewals remain recorded; a subsequent online check can grant them
    once their own service period starts. Other grant sources are combined by
    the canonical snapshot, not modified by this helper.
    """
    from .subscription_rules055i import aware_datetime, current_expiry
    if aware_datetime(now) is None:
        return None
    if not current_expiry(projected, now):
        return projected if aware_datetime(projected) is not None else None
    # Positive independently recorded periods can cover a refunded interval,
    # but must cover it continuously. Never bridge an uncovered gap or extend
    # the stored projection. Ordinary partial refunds retain their prior policy.
    surviving = []
    for start, stop in surviving_intervals:
        if aware_datetime(start) is None or aware_datetime(stop) is None or stop <= start:
            return None
        surviving.append((start, stop))
    surviving.sort()
    end = projected
    for start, stop in refunded_intervals:
        if aware_datetime(start) is None or aware_datetime(stop) is None or stop <= start:
            return None
        if stop <= now or start >= end:
            continue
        cursor = max(now, start)
        target = min(stop, end)
        for valid_start, valid_end in surviving:
            if valid_end <= cursor:
                continue
            if valid_start > cursor:
                break
            cursor = max(cursor, valid_end)
            if cursor >= target:
                break
        if cursor < target:
            if cursor == now:
                return None
            end = min(end, cursor)
    return end


def continuous_recorded_end(projected, now, intervals):
    """For ambiguous reversed legacy evidence, grant only independently proven
    continuous coverage. Never rewrite a stored projection or infer a missing date.
    """
    from .subscription_rules055i import aware_datetime, current_expiry
    if not current_expiry(projected, now):
        return None
    valid = []
    for start, end in intervals:
        if aware_datetime(start) is None or aware_datetime(end) is None or end <= start:
            return None
        valid.append((start, end))
    cursor = now
    for start, end in sorted(valid):
        if end <= cursor:
            continue
        if start > cursor:
            break
        cursor = min(projected, end)
        if cursor == projected:
            break
    return cursor if cursor > now else None
