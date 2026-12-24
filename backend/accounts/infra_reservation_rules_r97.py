"""Conservative, integer-kobo reservation rules. No provider purchase authority."""
import re
from .infra_budget_rules_r96 import CAP


def validate_reservation(key, amount, purpose):
    if not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,80}',key):
        raise ValueError('Invalid obligation identity')
    if type(amount) is not int or not 1<=amount<=CAP:
        raise ValueError('Invalid obligation amount')
    if not isinstance(purpose,str) or not 4<=len(purpose.strip())<=120:
        raise ValueError('Invalid obligation purpose')
    return key,amount,purpose.strip()


def projected_admission(budget, amount):
    if type(amount) is not int or not 1<=amount<=CAP:raise ValueError('Invalid amount')
    if budget.get('admission_allowed') is not True:return False
    # Forecast may include unknown untracked commitments: conservative upper bound.
    return budget['exposure_kobo']+amount<=CAP and budget['projected_kobo']+amount<=CAP


def validate_settlement(amount):
    # Record actual overage honestly rather than hiding it. Does not authorize spending.
    if type(amount) is not int or not 0<=amount<=10**12:
        raise ValueError('Invalid observed settled amount')
    return amount
