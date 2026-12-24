def cash_reconciliation(opening,closing,movement):
    if any(type(n) is not int for n in (opening,closing,movement)):raise ValueError('Integer kobo required')
    return {'ledger_opening_kobo':opening,'ledger_closing_kobo':closing,'net_cash_flow_kobo':movement,'difference_kobo':closing-opening-movement,'external_opening_balance_verified':False}
