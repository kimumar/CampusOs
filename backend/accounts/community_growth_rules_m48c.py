"""Pure display calculations; no entitlement, payments, or new tracking."""
def observed_ratio(n, d):
    if type(n) is not int or type(d) is not int or not 0 <= n <= d:
        raise ValueError('Invalid aggregate evidence')
    return None if d == 0 else round(100*n/d, 2)


def activity_breakdown(total, consented, observed):
    if any(type(v) is not int for v in (total, consented, observed)) or not 0 <= observed <= consented <= total:
        raise ValueError('Invalid activity counts')
    return {'eligible_accounts': total, 'consented_accounts': consented,
            'observed_accounts': observed, 'consented_without_recent_record': consented-observed,
            'activity_unknown': total-consented,
            'observed_percent_of_consented': observed_ratio(observed, consented)}
