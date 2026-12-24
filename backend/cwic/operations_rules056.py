"""Pure operational diagnostics. These labels never authorize a repair."""
from datetime import timedelta

# Explicit versioned, low-cardinality event allowlist; no event payload is copied.
OBSERVED_KINDS = (
    'finance.payment_verified', 'finance.payment_reversed', 'finance.payout_cancelled',
    'system.feature.changed', 'governance.request.reviewed', 'governance.request.withdrawn', 'governance.appeal.submitted', 'trust.account_security_changed',
    'academic.membership.changed', 'academic.registry.reviewed', 'academic.representative.claimed',
    'connect.announcement.published', 'circle.session.scheduled', 'opportunity.deadline.approaching',
)

def task_state(now, next_due, lease_until, failures, last_success, enabled=True):
    if not enabled:
        return 'disabled'
    if lease_until and lease_until > now:
        return 'running'
    if lease_until and lease_until <= now:
        return 'abandoned lease'
    if failures:
        return 'retry due' if next_due <= now else 'retry waiting'
    if next_due <= now - timedelta(minutes=15):
        return 'overdue'
    if last_success is None:
        return 'not yet successful'
    return 'scheduled'


def retry_seconds(failures):
    if type(failures) is not int or failures < 1:
        raise ValueError('Invalid failure count')
    return min(86400, 60 * 2 ** min(failures, 10))


def proportion(numerator, denominator):
    if type(numerator) is not int or type(denominator) is not int or not 0 <= numerator <= denominator:
        raise ValueError('Invalid counts')
    return round(100 * numerator / denominator, 1) if denominator else None
