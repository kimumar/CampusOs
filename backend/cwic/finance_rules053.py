"""Pure exact-money rules for reviewed bank settlement and financial reports."""
from decimal import Decimal, InvalidOperation
import re

EXPENSE_ACCOUNTS=frozenset({'hosting_expense','api_expense','marketing_expense','software_expense','professional_expense','office_expense','other_expense'})
ASSETS=frozenset({'bank','provider_clearing','payout_clearing','partner_receivable','ambassador_receivable','equipment_cost','accumulated_depreciation'})
LIABILITIES=frozenset({'deferred_revenue','partner_payable','student_referral_payable','tax_payable','ambassador_payable'})
EQUITY=frozenset({'owner_capital','owner_drawings'})
REVENUE=frozenset({'subscription_revenue','commercial_revenue','asset_disposal_gain'})
EXPENSES=EXPENSE_ACCOUNTS|{'commission_expense','processing_expense','tax_expense','depreciation_expense','asset_disposal_loss','commercial_direct_cost_expense','subscription_discount_expense'}

def minor(value):
    if not isinstance(value,str) or not re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,2})?',value):raise ValueError('Amount must be a nonnegative naira decimal with at most two decimal places')
    try: n=int(Decimal(value)*100)
    except InvalidOperation as e:raise ValueError('Invalid amount') from e
    return n

def settlement_lines(gross, fee, net):
    if any(type(n) is not int or n<0 for n in (gross,fee,net)) or gross<=0 or net+fee!=gross:raise ValueError('Gross must equal net plus actual provider fee')
    return ([('bank',net,0)] if net else [])+([('processing_expense',fee,0)] if fee else [])+[('provider_clearing',0,gross)]

def expense_lines(account, amount):
    if account not in EXPENSE_ACCOUNTS or type(amount) is not int or amount<=0:raise ValueError('Invalid expense')
    return [(account,amount,0),('bank',0,amount)]

def summarize(rows):
    """Rows are (account, debits, credits), for one specified time scope."""
    balances={}; debits=credits=0
    for account,d,c in rows:
        if type(d) is not int or type(c) is not int or min(d,c)<0 or account in balances:raise ValueError('Invalid aggregate')
        balances[account]=d-c;debits+=d;credits+=c
    known=ASSETS|LIABILITIES|EQUITY|REVENUE|EXPENSES
    unknown=sorted(set(balances)-known)
    revenue=-sum(balances.get(a,0) for a in REVENUE)
    expenses=sum(balances.get(a,0) for a in EXPENSES)
    return {'balances_kobo':balances,'debit_kobo':debits,'credit_kobo':credits,'balanced':debits==credits,'unclassified_accounts':unknown,'revenue_kobo':revenue,'expenses_kobo':expenses,'surplus_kobo':revenue-expenses,'assets_kobo':sum(balances.get(a,0) for a in ASSETS),'liabilities_kobo':-sum(balances.get(a,0) for a in LIABILITIES),'equity_before_earnings_kobo':-sum(balances.get(a,0) for a in EQUITY)}
