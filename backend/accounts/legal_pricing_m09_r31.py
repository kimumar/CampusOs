"""Current prospective price addendum; accepted document bytes stay immutable."""
PRICING_KEYS=frozenset(('terms','subscription-refund'))
NOTICE=('The published document below is retained verbatim for versioned acknowledgement. '
        'Any historical subscription price quoted in it is not the price for a new purchase. '
        'Use the current prospective price disclosure above. Existing agreements and refund rights are unchanged.')


def disclosure(key, *, quote=None):
    if key not in PRICING_KEYS:return None
    from .policy_runtime_m09 import pricing_disclosure
    data=quote if quote is not None else pricing_disclosure()
    return {'policy_id':data['policy_id'],'configuration_sha256':data['configuration_sha256'],
            'paragraphs':data['paragraphs'],'notice':NOTICE}
