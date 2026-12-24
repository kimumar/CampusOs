"""Deterministic Google lifecycle guards shared by live and historical flows."""
TERMINAL = ('SUBSCRIPTION_STATE_EXPIRED', 'SUBSCRIPTION_STATE_PENDING_PURCHASE_CANCELED', 'SUPERSEDED')


def receipt_state(provider_state, order_state=None, *, superseded=False):
    # A refund does not necessarily cancel the recurring agreement. Preserve a
    # blocking REFUNDED state until Google itself confirms termination.
    if superseded:
        return 'SUPERSEDED'
    if provider_state in TERMINAL:
        return provider_state
    return 'REFUNDED' if order_state == 'REFUNDED' else provider_state


def allow_known_refresh(*, configured, student, existing, matching, internal):
    return bool(configured and (student or (internal and existing and matching)))


def historical_period(evidence, *, existing, quote_created, overlapping, intro_exists):
    if existing:
        return
    if quote_created is None or quote_created > evidence['service_start']:
        raise ValueError('Original checkout must predate historical service')
    if overlapping:
        raise ValueError('Overlapping historical funded period requires review')
    if evidence['intro'] and intro_exists:
        raise ValueError('Duplicate introductory period requires review')


def reservation_identity(row):
    return (row.pk, row.user_id, row.offer, row.policy_id, row.intro_price_kobo,
            row.monthly_price_kobo, row.provider_readback_sha256, row.state, row.purchase_digest)


def assert_reservation_unchanged(before, after):
    if before != reservation_identity(after):
        raise ValueError('Checkout reservation changed; refresh provider evidence')


def refresh_witness(row):
    """Compare committed receipt identity/state before and after provider I/O."""
    if row is None:return None
    return (row.pk,row.user_id,row.provider,row.reference,row.sandbox,row.token_digest,row.state,row.expires_at,row.checked_at)


def assert_refresh_unchanged(before, after):
    if before != refresh_witness(after):
        raise ValueError('Purchase changed during provider verification; refresh')


def assert_latest_order_period(previous, incoming, incoming_id):
    # Historical refund processing belongs to the existing history/refund flow;
    # a delayed older order cannot replace the current subscription projection.
    if previous is not None and (incoming is None or
            (previous.order_id != incoming_id and incoming['service_end'] <= previous.service_end)):
        raise ValueError('Older order cannot replace the latest purchase; review history')
