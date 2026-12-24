"""Bounded cross-gateway readback selection. No money or provider calls."""
from dataclasses import dataclass
from datetime import datetime, timezone

ROUTES = ('paystack', 'opay_sandbox', 'opay_live')

@dataclass(frozen=True)
class Candidate:
    route: str
    pk: int
    checked_at: datetime | None
    reference: str = ''
    user_id: object = None


def bounded_candidates(candidates, limit):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError('Limit must be 1–50')
    # At most one bounded page per gateway. Oldest first across all gateways;
    # never give a second provider its own additional call budget.
    if len(candidates) > len(ROUTES) * limit:
        raise ValueError('Unbounded checkout candidates')
    seen = set()
    for row in candidates:
        if (not isinstance(row, Candidate) or row.route not in ROUTES
                or type(row.pk) is not int or row.pk <= 0
                or (row.checked_at is not None and (not isinstance(row.checked_at, datetime)
                    or row.checked_at.utcoffset() is None))):
            raise ValueError('Invalid checkout candidate')
        key = (row.route, row.pk)
        if key in seen:
            raise ValueError('Duplicate checkout candidate')
        seen.add(key)
    return sorted(candidates, key=lambda r: (r.checked_at or datetime.min.replace(tzinfo=timezone.utc), r.pk, r.route))[:limit]


def execute_candidates(candidates, limit, *, handlers, checkpoint):
    from collections import Counter
    rows = bounded_candidates(candidates, limit)
    if any(row.route not in handlers for row in rows):
        raise ValueError('Missing checkout route')
    outcomes = Counter(); routes = Counter()
    for row in rows:
        checkpoint()
        outcome = handlers[row.route](row)
        if outcome not in ('settled','sandbox_verified','verified','pending','unresolved','review','retryable','throttled','superseded','provider_unavailable','not_found','readback_unresolved'):
            raise ValueError('Unknown checkout recovery outcome')
        outcomes[outcome] += 1; routes[row.route] += 1
    return {'checked':len(rows), 'outcomes':dict(outcomes), 'routes':dict(routes)}
