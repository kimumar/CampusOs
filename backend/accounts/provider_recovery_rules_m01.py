"""Pure fail-closed rules for provider recovery; no debit or network operations."""
from datetime import datetime, timezone
from .commerce_rules_m01 import valid_plan, valid_plan_identity, token_digest
from .paystack_live_rules_m01 import code, aware

TERMINAL_GOOGLE = ('SUBSCRIPTION_STATE_EXPIRED','SUBSCRIPTION_STATE_PENDING_PURCHASE_CANCELED','SUPERSEDED')
TERMINAL_AGREEMENT = ('cancelled','complete','completed')


def exact_plan(row, *, name, mode, amount_kobo=100000):
    if not isinstance(row,dict) or row.get('name')!=name or row.get('domain')!=mode:return False
    try: plan=code(row.get('plan_code'),'PLN')
    except ValueError:return False
    return valid_plan(row,code=plan,amount=amount_kobo) and row.get('invoice_limit',0) in (0,None)


def unique_plan(rows, *, name, mode, amount_kobo=100000):
    matches=[r for r in rows if isinstance(r,dict) and r.get('name')==name]
    if not matches:return None
    if len(matches)!=1 or not exact_plan(matches[0],name=name,mode=mode,amount_kobo=amount_kobo):raise ValueError('Conflicting provider plan; review required')
    return matches[0]['plan_code']


def start_time(value):
    if type(value) is int:return datetime.fromtimestamp(value,timezone.utc)
    return aware(value)


def agreement_match(row, *, customer_id, customer_code, plan, authorization, start, amount_kobo=100000):
    if not isinstance(row,dict) or row.get('domain')!='live':return False
    c=row.get('customer') or {};p=row.get('plan') or {};a=row.get('authorization') or {}
    if not all(isinstance(x,dict) for x in (c,p,a)):return False
    actual_amount=row.get('amount')
    if (c.get('id')!=customer_id or c.get('customer_code')!=customer_code
            or not valid_plan_identity(p,code=plan) or a.get('authorization_code')!=authorization
            or type(actual_amount) is not int or actual_amount<=0 or actual_amount%100
            or (amount_kobo is not None and actual_amount!=amount_kobo)):
        return False
    try:return abs((start_time(row.get('start'))-start).total_seconds())<=1 and bool(code(row.get('subscription_code'),'SUB'))
    except (ValueError,OverflowError,OSError,TypeError):return False


def unique_agreement(rows, **expected):
    matches=[r for r in rows if agreement_match(r,**expected)]
    if len(matches)!=1:raise ValueError('Agreement ambiguous or absent; never repeat a debit request')
    return matches[0]['subscription_code']


def recover_agreement_identity(rows, *, pinned_plan=None, **expected):
    """Recover an interrupted creation across plan rotations, never guess.

    Exact original customer, card authorization, start time and frozen amount
    are required. A pinned plan cannot be substituted. An unpinned legacy
    intent must uniquely match across ALL returned plans.
    """
    matches=[]
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('plan'),dict):continue
        try:plan=code(row['plan'].get('plan_code'),'PLN')
        except ValueError:continue
        if pinned_plan is not None and plan!=pinned_plan:continue
        if agreement_match(row,plan=plan,**expected):
            matches.append((row['subscription_code'],plan))
    if len(matches)!=1:raise ValueError('Agreement ambiguous or absent; never repeat a debit request')
    return matches[0]


def linked_identity(new_digest, old_token, old_owner, user_id, *, sandbox):
    old_digest=token_digest(old_token)
    if old_digest==new_digest or old_owner!=user_id or sandbox:raise ValueError('Linked purchase ownership conflict')
    return old_digest


def reservation_transition(state, *, bound_digest, digest, paid_order, cancelled):
    if state!='open' or (bound_digest and bound_digest!=digest):raise ValueError('Reservation ownership conflict')
    if paid_order and cancelled:raise ValueError('Contradictory purchase state')
    return 'consumed' if paid_order else 'cancelled' if cancelled else 'open'


def renewal_can_post(*, paid, earliest, now, paid_until, previous_end):
    # The legacy writer extends from now or current access. Do not silently grant
    # a second month or shift a delayed historical invoice onto a future period.
    from datetime import timedelta
    return bool(paid_until==previous_end and previous_end and paid>=earliest-timedelta(hours=24) and abs((paid-previous_end).total_seconds())<=86400 and abs((now-paid).total_seconds())<=86400)
