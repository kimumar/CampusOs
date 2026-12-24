"""Independent bank matching checks; no inferred FX or new payouts."""
def google_bank_matches(*, bank_credit, allocated_net, allocation_net, gross, event_at, bank_at, now):
    return (all(type(n) is int for n in (bank_credit,allocated_net,allocation_net,gross))
            and 0<allocation_net<=gross and allocated_net==bank_credit and allocation_net<=allocated_net
            and event_at is not None and bank_at is not None and event_at<=bank_at<=now)


def paystack_bank_matches(*,gross,fee,net,deduction,allocated_gross,allocated_deduction,bank_credit,payment_gross,payment_verified_at,settled_at,bank_at,now,reference_matches):
    """Revalidate complete settlement arithmetic and chronology before payout.
    Mixed, missing or inconsistent allocations must remain pending.
    """
    values=(gross,fee,net,deduction,allocated_gross,allocated_deduction,bank_credit,payment_gross)
    if any(type(n) is not int for n in values) or min(values)<0:return False
    dates=(payment_verified_at,settled_at,bank_at,now)
    if any(d is None or getattr(d,'tzinfo',None) is None or d.utcoffset() is None for d in dates):return False
    return (reference_matches is True and 0<payment_gross<=gross and 0<net==bank_credit and gross==fee+net+deduction
            and allocated_gross==gross and allocated_deduction==deduction and payment_verified_at<=settled_at<=bank_at<=now)
