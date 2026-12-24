"""Pure M01 policy decisions, independent of database or provider."""

def eligible_for_intro(*, active, verified, complimentary, prior_paid):
    return active is True and verified is True and complimentary is False and prior_paid is False


def verified_intro_can_activate(*, prior_paid, provider_confirmed, quoted, amount):
    # Existing verified quotes survive later price changes and complimentary grants.
    return (prior_paid is False and provider_confirmed is True and
            type(quoted) is int and quoted > 0 and type(amount) is int and amount == quoted)
