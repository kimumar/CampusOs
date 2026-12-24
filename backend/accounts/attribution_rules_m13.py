"""Prospective attribution and completeness rules. Neither makes a payout payable."""
from .business_rules_m09 import defaults,validate,commission
from .evidence_rules_m13 import chronological


def binding_terms(policy, *, active, verified, service_until, at, accepted_at, activated_at):
    if (policy is not None and active and verified and accepted_at is not None and
            activated_at is not None and service_until is not None and
            accepted_at <= activated_at <= at < service_until):
        return 'ambassador',validate(policy)
    # Ordinary M01 remains authoritative until an approved financial activation.
    return 'ordinary',defaults()


def complete_history(expected, rows):
    expected=list(expected)
    if not expected:raise ValueError('No qualifying source history')
    if len(expected)!=len(set(expected)):raise ValueError('Duplicate provider source')
    actual=[(r['provider'],r['source_id']) for r in rows]
    if set(actual)!=set(expected):raise ValueError('Incomplete or unexpected captured history')
    return chronological(rows)


def planned_personal(configuration, kind, ordinal):
    if kind not in ('ordinary','ambassador'):raise ValueError('Unknown binding class')
    return commission(validate(configuration),ordinal,kind=='ambassador')
