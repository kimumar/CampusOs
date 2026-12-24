"""Journal-backed reward evidence; never an eligibility or payout decision."""
from .business_rules_m09 import integer

MAX = 10**15
REWARD_CATEGORIES = {'personal_commission','achievement_bonus','campus_revenue',
                     'commercial_commission','annual_profit_share','university_month_profit'}


def classify_reward(category, appointment_id, amount, journal_lines, *, reversal=False,
                    recovery=0, cumulative=0, original_amount=None):
    """Require an exact balanced journal and exact commission/payable movements.

    Embedded settlement journals may contain other accounts, but may not hide
    an opposing movement or a second reward in the same journal.
    """
    if category not in REWARD_CATEGORIES or type(reversal) is not bool:
        raise ValueError('Invalid reward classification')
    integer(amount,1,MAX); integer(recovery,0,amount)
    payable = 'student_referral_payable' if category=='personal_commission' and not appointment_id else 'ambassador_payable'
    if reversal:
        integer(original_amount,1,MAX); integer(cumulative,amount,original_amount)
        expected = [('commission_expense',0,amount)]
        if amount-recovery:expected.append((payable,amount-recovery,0))
        if recovery:expected.append(('ambassador_receivable',recovery,0))
    else:
        if recovery or cumulative or original_amount is not None:raise ValueError('Unexpected reversal fields')
        expected = [('commission_expense',amount,0),(payable,0,amount)]
    if not isinstance(journal_lines,(list,tuple)) or not 2<=len(journal_lines)<=100:
        raise ValueError('Bounded reward journal required')
    for account,debit,credit in journal_lines:
        if not isinstance(account,str) or not account:raise ValueError('Invalid account')
        integer(debit,0,MAX);integer(credit,0,MAX)
        if bool(debit)==bool(credit):raise ValueError('Invalid journal line')
    if sum(d-c for _,d,c in journal_lines):raise ValueError('Unbalanced reward journal')
    reward_accounts={'commission_expense','ambassador_payable','student_referral_payable','ambassador_receivable'}
    if sorted(row for row in journal_lines if row[0] in reward_accounts)!=sorted(expected):
        raise ValueError('Reward journal source conflict')
    return ('replacement_pool' if category=='university_month_profit' else 'reward_ledger')+('_reversal' if reversal else '_accrual')
