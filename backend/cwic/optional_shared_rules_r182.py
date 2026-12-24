"""Residual shared inference allocation; pure, no new counter or quota pool."""
from .ai_quota_rules_m25b import lane_allocation
from .capacity_rules_m27b import LANES


def released_seconds(safe, used, master):
    if type(safe) is not int or not 1<=safe<=86400 or type(master) is not int or not 0<=master<=safe:
        raise ValueError('Invalid shared capacity')
    if type(used) is not dict or set(used)!=set(LANES) or any(type(n) is not int or n<0 for n in used.values()) or sum(used.values())>master:
        raise ValueError('Invalid shared usage')
    # Legacy reservations remain charged to the master. All Free, support and
    # owner optional reservations use the same free_promo lane row.
    return max(0,min(lane_allocation(safe,'free_promo')-used['free_promo'],safe-master))
