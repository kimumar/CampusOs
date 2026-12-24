"""Single optional-work admission; never authorizes a new charge.
Essential authentication, revocation, payments and statutory operations are excluded.
"""
from django.db import transaction
from .infra_reservation_r97 import lock_gate
from .infra_budget_r96 import current_budget

class OptionalBudgetDenied(ValueError):pass

@transaction.atomic
def require_optional_budget():
    lock_gate(read_only=True)
    result=current_budget()
    if not result['admission_allowed']:
        raise OptionalBudgetDenied('Current infrastructure budget evidence required')
    return result
