"""Shared deterministic policy and provider-evidence invariants (no I/O)."""

ORDER_MUTABLE_FIELDS = ('tax_kobo', 'developer_net_kobo', 'refund_kobo', 'state', 'event_at')


def assert_order_transition(previous, incoming):
    """Reject stale or contradictory snapshots, including same-event conflicts.

    A refunded order cannot be resurrected by later inconsistent provider data.
    Pending refunds may resolve without an increase in the refunded amount.
    """
    if incoming['event_at'] < previous.event_at or incoming['refund_kobo'] < previous.refund_kobo:
        raise ValueError('Stale order snapshot')
    if incoming['event_at'] == previous.event_at and any(
            incoming[k] != getattr(previous, k) for k in ORDER_MUTABLE_FIELDS):
        raise ValueError('Conflicting order evidence at the same event time')
    if previous.state == 'REFUNDED' and incoming['state'] != 'REFUNDED':
        raise ValueError('Final refunded order cannot be resurrected')
    if previous.refund_kobo and incoming['state'] in ('PENDING', 'PROCESSED', 'CANCELED'):
        raise ValueError('Refunded principal conflicts with order state')


def restrict_features(features, tiers, disabled):
    """Apply restrictions after the canonical business tier projection."""
    result = dict(features)
    for key in disabled:
        if key in result:
            result[key] = False
    if 'academics' in disabled:
        for key, tier in tiers.items():
            if tier == 'academic':
                result[key] = False
    if not result.get('connect', False):
        result['connect_integration'] = False
    return result


def feature_allowed(state, feature, academic_switches):
    """Restrictive projection; a switch never creates a missing entitlement."""
    features=state.get('features',{})
    disabled=set(state.get('remote_disabled_features',[]))
    if feature!='account' and (state.get('maintenance_mode') or feature in disabled):return False
    if feature in academic_switches:
        parent='account' if feature=='challenges' else 'academics'
        return bool(features.get(parent,False) and 'academics' not in disabled)
    if feature=='connect_integration' and ('academics' in disabled or not features.get('connect',False)):
        return False
    return bool(features.get(feature,False))
