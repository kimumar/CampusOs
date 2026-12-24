"""Google Orders refund history, exact amounts only; no inferred tax allocation."""


def refund_principal(history, state, gross, money):
    if not isinstance(history, dict):
        raise ValueError('Invalid order history')
    partials = history.get('partialRefundEvents', [])
    if not isinstance(partials, list) or len(partials) > 1000:
        raise ValueError('Invalid partial refund history')
    partial = 0
    identities = set()
    for event in partials:
        if not isinstance(event, dict) or event.get('state') not in ('PENDING', 'PROCESSED_SUCCESSFULLY'):
            raise ValueError('Unknown partial refund state')
        if event['state'] == 'PENDING':
            continue
        details = event.get('refundDetails')
        if not isinstance(details, dict):
            raise ValueError('Missing partial refund details')
        amount = money(details.get('total'))
        if amount <= 0 or ('tax' in details and money(details['tax']) > amount):
            raise ValueError('Invalid partial refund amount')
        # Older order snapshots may not provide timestamps. Where identity is
        # available reject duplicate event evidence instead of double-counting.
        if event.get('createTime') and event.get('processTime'):
            key = (event['createTime'], event['processTime'])
            if key in identities:
                raise ValueError('Duplicate partial refund event')
            identities.add(key)
        partial += amount
    if partial > gross:
        raise ValueError('Refund exceeds original charge')
    final = history.get('refundEvent')
    if state == 'REFUNDED':
        if not isinstance(final, dict) or not isinstance(final.get('refundDetails'), dict):
            raise ValueError('Missing final refund evidence')
        details = final['refundDetails']
        amount = money(details.get('total'))
        if amount <= 0 or ('tax' in details and money(details['tax']) > amount):
            raise ValueError('Invalid final refund amount')
        # A provider may expose the entire refunded principal or the final
        # remaining amount after prior partial refunds. Both must prove gross.
        if amount != gross and partial + amount != gross:
            raise ValueError('Final refund does not reconcile to gross')
        return gross
    if final:
        raise ValueError('Final refund evidence conflicts with order state')
    if state == 'PARTIALLY_REFUNDED' and not 0 < partial < gross:
        raise ValueError('Partial refund amount mismatch')
    if state == 'PENDING_REFUND' and partial >= gross:
        raise ValueError('Pending refund conflicts with refunded principal')
    if state in ('PENDING', 'PROCESSED', 'CANCELED') and partial:
        raise ValueError('Refund evidence conflicts with order state')
    return partial
