"""Integer kobo; no accounting estimate or actual transfer."""
def collect(total, received, credit):
    if any(type(v) is not int for v in (total,received,credit)) or not 0<=received<total or not 0<credit<=total-received:raise ValueError('Credit exceeds remaining invoice balance')
    return [('bank',credit,0),('deferred_revenue',0,credit)],received+credit==total

def unused_return(total,received,used,unit,returned,debit):
    if any(type(v) is not int for v in (total,received,used,unit,returned,debit)) or not 0<=received<=total or unit<=0 or not 0<=used*unit<=total or used<0 or not 0<=returned<=received or debit>=0:raise ValueError('Invalid refund evidence')
    # Conservatively treat every ever-allocated seat as fully consumed. No pro rata
    # refunds or revenue reversals until an approved policy exists.
    if -debit>received-used*unit-returned:raise ValueError('Return exceeds unallocated collected advance')
    return [('deferred_revenue',-debit,0),('bank',0,-debit)]
