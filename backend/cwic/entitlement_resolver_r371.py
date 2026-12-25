"""Canonical Campus Walk entitlement resolver.

Account entitlement is evaluated from authoritative subscription, expiry,
sponsorship and complimentary/lifetime grants. Connectivity never grants,
extends or elevates entitlement. Dedicated offline premium authorization is
cancelled: when premium cannot be safely established, premium-only capability
is denied while approved Free capability remains.
"""
from django.utils import timezone
from .subscription_rules055i import snapshot


PREMIUM_FEATURES = frozenset({'gigs', 'opportunities'})
FREE_FEATURES = frozenset({
    'account', 'courses', 'timetable', 'smart_notes', 'planner', 'recall',
    'academics', 'pulse', 'connect_integration', 'cv', 'questions',
})


def resolve(user, now=None, *, connected=True):
    from .access056 import decisions
    now = timezone.now() if now is None else now
    result = dict(decisions(user, now))
    premium = bool(result.get('paid_access'))
    # Losing connectivity never grants or elevates entitlement. Premium is
    # denied unless a live authoritative evaluation can establish it.
    if not connected:
        premium = False
        result['paid_access'] = False
        features = dict(result.get('features') or {})
        paid_features = set(result.get('paid_features') or PREMIUM_FEATURES)
        for key in list(features):
            if key in PREMIUM_FEATURES or key in paid_features:
                features[key] = False
        result['features'] = features
        result['paid_features'] = sorted(paid_features)
    result['premium'] = premium
    result['connected'] = bool(connected)
    result['offline_hours'] = 0
    return result


def capability(user, feature, now=None, *, connected=True):
    from .access056 import allowed
    resolved = resolve(user, now, connected=connected)
    if not connected and feature in PREMIUM_FEATURES:
        return False
    if feature in PREMIUM_FEATURES and not resolved.get('paid_access'):
        return False
    return bool(allowed(user, feature, now) if connected else resolved.get('features', {}).get(feature))


def snapshot_state(user, now=None):
    return snapshot(user, timezone.now() if now is None else now)
