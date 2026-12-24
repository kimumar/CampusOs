"""Conservative budget and credit reconciliation. Values are integer kobo."""
from datetime import timedelta

CAP = 500_000
MAX_AGE = timedelta(hours=24)


def budget(actual, committed, reserved, projected, recorded):
    values = (actual, committed, reserved, projected, recorded)
    if any(type(x) is not int or not 0 <= x <= 10**12 for x in values):
        raise ValueError('Invalid infrastructure cost evidence')
    # Commitments/reservations exclude costs already in actual and each other.
    # The larger of ledger and attested invoices is used, not added twice.
    floor = max(actual, recorded)
    exposure = floor + committed + reserved
    forecast = max(exposure, projected)
    return {'actual_kobo':actual,'recorded_kobo':recorded,'committed_kobo':committed,
            'reserved_kobo':reserved,'exposure_kobo':exposure,'projected_kobo':forecast,
            'remaining_kobo':CAP-exposure,'warning':forecast*5>=CAP*4,
            'admission_allowed':forecast<=CAP}


def fresh(observed, now):
    return (observed is not None and observed.utcoffset() is not None and now.utcoffset() is not None
            and timedelta(0) <= now-observed <= MAX_AGE)


def reduced_limit(old, attempted, remaining):
    if any(type(x) is not int or x<0 for x in (old,attempted,remaining)) or attempted>old:
        raise ValueError('Invalid credit reconciliation')
    # Account for actual provider balance without refunding any uncertain local attempts.
    return min(old, attempted+remaining)
