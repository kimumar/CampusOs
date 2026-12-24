"""Exact-money rules shared by the API and approval service."""
MINIMUM_KOBO = 100_000


def validated_minimum(value):
    if type(value) is not int or not 1<=value<=1000000000:raise ValueError('Invalid withdrawal minimum')
    return value


def balances(qualified, pending, reserved, paid, minimum=MINIMUM_KOBO):
    validated_minimum(minimum)
    if any(type(x) is not int or x < 0 for x in (qualified,pending,reserved,paid)):
        raise ValueError('Invalid wallet totals')
    from .payout_recovery_rules_m01 import exposure
    risk = exposure(qualified, paid, reserved)
    net = qualified - reserved - paid
    return {'qualified_kobo':qualified,'pending_kobo':pending,'reserved_kobo':reserved,'paid_kobo':paid,
            'available_kobo':max(0,net),**risk,'minimum_payout_kobo':minimum}


def require_amount(amount, available, minimum=MINIMUM_KOBO):
    validated_minimum(minimum)
    if type(amount) is not int or amount < minimum:
        raise ValueError(f'Minimum withdrawal is ₦{minimum//100:,}.{minimum%100:02d}.')
    if type(available) is not int or amount > available:
        raise ValueError('Insufficient verified settled earnings.')
    return amount
