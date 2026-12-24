"""Exact case-specific approved sponsorship amounts; never infer contractual terms."""
def recognition_lines(received,returned,consumed_cap,recognized,amount):
    if any(type(v) is not int or v<0 for v in (received,returned,consumed_cap,recognized,amount)) or not 0<amount<=min(received-returned,consumed_cap)-recognized:
        raise ValueError('Recognition exceeds funded, delivered, unrecognized balance')
    return [('deferred_revenue',amount,0),('commercial_revenue',0,amount)]

def consumed_return_lines(recognized,prior,amount):
    if any(type(v) is not int or v<0 for v in (recognized,prior,amount)) or not 0<amount<=recognized-prior:
        raise ValueError('Return exceeds recognized service revenue')
    return [('commercial_revenue',amount,0),('bank',0,amount)]


def validate_sponsor_balances(received, unused_returned, recognized, consumed_refunded, consumed_cap):
    """Gross recognized service consumes deferred revenue once; later refunds debit
    revenue, not deferred revenue. Keep the two ledgers independent."""
    if any(type(v) is not int or v < 0 for v in (received, unused_returned, recognized, consumed_refunded, consumed_cap)):
        raise ValueError('Invalid sponsorship ledger amounts')
    if unused_returned + recognized > received or recognized > consumed_cap or consumed_refunded > recognized:
        raise ValueError('Sponsorship ledger balance conflict')
    return {'deferred_kobo': received-unused_returned-recognized,
            'net_recognized_kobo': recognized-consumed_refunded,
            'net_cash_kobo': received-unused_returned-consumed_refunded}
