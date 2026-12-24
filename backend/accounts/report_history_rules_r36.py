"""Bounded, fair retrospective report scheduling and monetary projection."""
from datetime import date,timedelta

def older_weeks(latest, earliest, cursor, limit=4):
    if type(limit) is not int or not 1<=limit<=16:raise ValueError('Invalid refresh limit')
    if latest.weekday()!=0 or earliest.weekday()!=0:raise ValueError('Monday required')
    high=latest-timedelta(weeks=4)
    if earliest>high:return [],''
    try:next_day=date.fromisoformat(cursor)
    except (ValueError,TypeError):next_day=high
    if next_day.weekday()!=0 or not earliest<=next_day<=high:next_day=high
    result=[]
    while len(result)<limit and next_day>=earliest:
        result.append(next_day);next_day-=timedelta(weeks=1)
    return result,(next_day if next_day>=earliest else high).isoformat()

def commercial_evidence(gross,refund,tax,cost,commission,reversed_commission):
    vals=(gross,refund,tax,cost,commission,reversed_commission)
    if any(type(v) is not int or v<0 for v in vals) or refund>gross or tax+cost>gross or reversed_commission>commission or commission>gross-tax-cost:
        raise ValueError('Commercial evidence bounds conflict')
    return {'gross_kobo':gross,'recorded_refund_kobo':refund,'retained_gross_kobo':gross-refund,'tax_kobo':tax,'direct_cost_kobo':cost,'commission_kobo':commission,'reversed_commission_kobo':reversed_commission,'retained_commission_kobo':commission-reversed_commission}
