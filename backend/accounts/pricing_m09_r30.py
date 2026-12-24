"""Approved prospective monthly pricing; historical provider evidence stays frozen."""
INTRO_KOBO = 30000
MONTHLY_KOBO = 70000
LEGACY_MONTHLY_KOBO = 100000

def standard_paid_amount(amount, *, intro):
    return type(amount) is int and (amount == INTRO_KOBO if intro else amount in (MONTHLY_KOBO, LEGACY_MONTHLY_KOBO))
