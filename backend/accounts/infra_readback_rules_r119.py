"""Conservative parsing of the documented Tavily usage response.
Usage is not proof of no-charge terms or of an invoice amount.
"""
def tavily_remaining(data):
    if not isinstance(data, dict) or not isinstance(data.get('key'), dict) or not isinstance(data.get('account'), dict):
        raise ValueError('Malformed usage response')
    key, account = data['key'], data['account']
    def amount(row, field):
        value = row.get(field)
        if type(value) is not int or not 0 <= value <= 2**31-1:
            raise ValueError('Invalid usage amount')
        return value
    # Require explicit zero PAYG exposure; an omitted/null value is not evidence.
    paygo_usage, paygo_limit = amount(account, 'paygo_usage'), amount(account, 'paygo_limit')
    used, cap = amount(account, 'plan_usage'), amount(account, 'plan_limit')
    key_used, key_cap = amount(key, 'usage'), amount(key, 'limit')
    if paygo_usage or paygo_limit or not cap or not key_cap:
        return 0, False
    return max(0, min(cap-used, key_cap-key_used)), True


def reduced_monthly(current, consumed_at_request, remaining):
    if any(type(n) is not int or n < 0 for n in (current, consumed_at_request, remaining)):
        raise ValueError('Invalid usage reconciliation')
    return min(current, consumed_at_request+remaining)
