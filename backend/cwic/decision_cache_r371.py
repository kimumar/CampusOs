"""Request-scoped cache for canonical entitlement decisions.

Authenticated student endpoints such as /me evaluate access more than once.
The cache is limited to one HTTP request and keyed by the account fields that
change entitlement, so a later request always re-evaluates.
"""
from contextvars import ContextVar
from copy import deepcopy

_CACHE = ContextVar('cw_decision_cache', default=None)


class DecisionCacheMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _CACHE.set({})
        try:
            return self.get_response(request)
        finally:
            _CACHE.reset(token)


def cache_key(user, now, live):
    return (
        getattr(user, 'pk', None),
        getattr(user, 'paid_until', None),
        getattr(user, 'google_paid_until', None),
        getattr(user, 'sponsored_until', None),
        getattr(user, 'complimentary_until', None),
        getattr(user, 'ambassador_until', None),
        getattr(user, 'complimentary_lifetime', None),
        getattr(user, 'trial_expires_at', None),
        getattr(user, 'email_verified', None),
        getattr(user, 'is_active', None),
        None if live else now,
    )


def cached_decisions(user, now, live, compute):
    cache = _CACHE.get()
    key = cache_key(user, now, live)
    if live and cache is not None and key in cache:
        return deepcopy(cache[key])
    result = compute()
    if live and cache is not None:
        cache[key] = deepcopy(result)
    return result
