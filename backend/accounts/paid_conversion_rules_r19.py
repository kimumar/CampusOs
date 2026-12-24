"""Pure reporting rules: one first retained paid period; no financial authority."""
from .evidence_rules_m13 import chronological


def first_retained_period(history,refunds,bound_at,start,end):
    ordered=chronological(history)
    if not ordered:raise ValueError('No exact paid history')
    keys={(r['provider'],r['source_id']) for r in ordered}
    if set(refunds)!=keys:raise ValueError('Incomplete refund evidence')
    for r in ordered:
        amount=refunds[(r['provider'],r['source_id'])]
        if type(amount) is not int or not 0<=amount<=r['gross_kobo']:raise ValueError('Invalid refund evidence')
    retained=next((r for r in ordered if refunds[(r['provider'],r['source_id'])]<r['gross_kobo']),None)
    if retained is None:return None
    if retained['service_start']<bound_at or retained['bank_at']<bound_at:return None
    return retained if start<=retained['bank_at']<end else None
