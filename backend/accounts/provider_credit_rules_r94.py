"""Conservative optional-provider credit limits. No paid spending is supported."""
from datetime import datetime, timezone

# Existing search ceilings remain upper bounds; other keyed providers remain
# off unless separately approved with provider-specific evidence and limits.
CAPS = {'tavily': (24, 744), 'exa': (40, 1240), 'brave': (4, 124),
        'jooble': (80, 2400), 'careerjet': (10, 310), 'himalayas': (60, 1860),
        'fcm_wake': (50, 1550), 'renewal_mail': (20, 620)}


def window(now):
    if not isinstance(now, datetime) or now.tzinfo is None:
        raise ValueError('Aware timestamp required')
    utc = now.astimezone(timezone.utc)
    return utc.date().replace(day=1), utc.date()


def valid_policy(provider, daily, monthly, evidence, zero_charge):
    caps = CAPS.get(provider)
    return bool(caps and type(daily) is int and type(monthly) is int and
                0 < daily <= caps[0] and daily <= monthly <= caps[1] and
                zero_charge is True and isinstance(evidence, str) and
                12 <= len(evidence.strip()) <= 240)
