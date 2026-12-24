"""Pure integer-kobo rules for the M13/M14 reward ledger.
No ORM, provider calls, journal writes, or implicit activation.
"""
from calendar import monthrange
from .business_rules_m09 import integer, percent, validate, ROLES, achievement


def add_months(value, months):
    integer(months, 0, 1200)
    if value is None or value.utcoffset() is None:
        raise ValueError('Timezone-aware date required')
    month_index = value.year * 12 + (value.month - 1) + months
    year, month0 = divmod(month_index, 12)
    month = month0 + 1
    day = min(value.day, monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def campus_split(net_kobo, policy, eligible_roles):
    p = validate(policy)
    integer(net_kobo, 1)
    roles = tuple(eligible_roles)
    if len(roles) != len(set(roles)) or any(role not in ROLES for role in roles):
        raise ValueError('Invalid eligible campus roles')
    pool = percent(net_kobo, p['campus_share_bps'])
    allocations = {role: percent(pool, p['role_share_bps'][role]) for role in ROLES if role in roles}
    allocated = sum(allocations.values())
    if allocated > pool:
        raise ValueError('Campus allocations exceed pool')
    return {'pool_kobo': pool, 'allocations_kobo': allocations,
            'unallocated_kobo': pool - allocated}


def achievement_increment(policy, subscriber_count, already_accrued_kobo):
    p = validate(policy)
    integer(already_accrued_kobo)
    target = achievement(p, subscriber_count, 0)['entitlement_kobo']
    return {'target_kobo': target,
            'increment_kobo': max(0, target - already_accrued_kobo),
            'excess_kobo': max(0, already_accrued_kobo - target)}


def cumulative_reversal(gross_kobo, reward_kobo, prior_refund_kobo, new_refund_kobo, prior_reversed_kobo):
    for value in (gross_kobo, reward_kobo, prior_refund_kobo, new_refund_kobo, prior_reversed_kobo):
        integer(value)
    if gross_kobo <= 0 or reward_kobo > gross_kobo or prior_refund_kobo + new_refund_kobo > gross_kobo:
        raise ValueError('Invalid cumulative refund')
    expected_prior = reward_kobo * prior_refund_kobo // gross_kobo
    if prior_reversed_kobo != expected_prior:
        raise ValueError('Prior reversal does not match cumulative refund')
    target = reward_kobo * (prior_refund_kobo + new_refund_kobo) // gross_kobo
    return target - prior_reversed_kobo


def personal_commission_hold_required(*, ledger_active, entry_exists, cash_eligible):
    """A prospective personal commission is held until its ledger liability is released."""
    return bool(ledger_active and not (entry_exists and cash_eligible))


def reversal_receivable(amount_kobo, current_net_kobo, paid_net_kobo):
    """Return only the *incremental* cash receivable created by a reversal.

    A reward can be partly paid and still have an unpaid payable balance. A
    reversal first removes that unpaid portion; only the amount by which the
    already-paid cash exceeds the new entitlement becomes a receivable.
    ``paid_net_kobo`` is paid allocations less all bank-evidenced cash returns.
    """
    integer(amount_kobo, 1)
    integer(current_net_kobo)
    integer(paid_net_kobo)
    if amount_kobo > current_net_kobo:
        raise ValueError('Reversal exceeds remaining reward entitlement')
    return min(amount_kobo, max(0, paid_net_kobo - current_net_kobo + amount_kobo))


def profit_pool(eligible_profit_kobo, reserve_kobo, share_bps):
    integer(eligible_profit_kobo, -10**15, 10**15)
    integer(reserve_kobo, 0, 10**15)
    integer(share_bps, 0, 10000)
    distributable = max(0, eligible_profit_kobo - reserve_kobo)
    return {'distributable_profit_kobo': distributable,
            'pool_kobo': percent(distributable, share_bps),
            'company_retained_kobo': distributable - percent(distributable, share_bps)}


def allocate_fifo(amount_kobo, entries):
    """Allocate a requested amount against ordered available ledger entries.

    entries: iterable of {id, available_kobo, account}. Returns exact allocations
    and an unallocated legacy remainder. It never invents available value.
    """
    integer(amount_kobo, 1)
    rows = list(entries)
    if len(rows) > 1000:
        raise ValueError('Allocation batch exceeds bound')
    seen = set(); remaining = amount_kobo; allocations = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'id', 'available_kobo', 'account'}:
            raise ValueError('Invalid allocation row')
        ident = integer(row['id'], 1, 2**63 - 1)
        available = integer(row['available_kobo'])
        if ident in seen or row['account'] not in ('student_referral_payable', 'ambassador_payable'):
            raise ValueError('Duplicate source or unknown liability account')
        seen.add(ident)
        take = min(remaining, available)
        if take:
            allocations.append({'id': ident, 'amount_kobo': take, 'account': row['account']})
            remaining -= take
        if not remaining:
            break
    return {'allocations': allocations, 'allocated_kobo': amount_kobo - remaining,
            'legacy_remainder_kobo': remaining}


def payout_journal_lines(amount_kobo, allocations):
    integer(amount_kobo, 1)
    totals = {'student_referral_payable': 0, 'ambassador_payable': 0}
    seen = set(); allocated = 0
    for row in allocations:
        if not isinstance(row, dict) or set(row) != {'amount_kobo', 'account'}:
            raise ValueError('Invalid payout allocation')
        n = integer(row['amount_kobo'], 1)
        account = row['account']
        if account not in totals:
            raise ValueError('Unknown payable account')
        totals[account] += n; allocated += n
    if allocated > amount_kobo:
        raise ValueError('Payout allocations exceed transfer')
    lines = []
    for account, value in totals.items():
        if value:
            lines.append((account, value, 0))
    legacy = amount_kobo - allocated
    if legacy:
        lines.append(('commission_expense', legacy, 0))
    lines.append(('bank', 0, amount_kobo))
    return lines


def allocate_recovery_fifo(amount_kobo, legacy_available_kobo, entries, *, legacy_first=True):
    """Allocate a returned bank credit to exact withdrawal sources.

    Entries are ordered by the caller and contain id, available_kobo, and the
    exact general-ledger account to credit. An entry may occur twice when part
    clears ``ambassador_receivable`` and the remainder restores its payable.
    ``legacy_first`` preserves the historical allocation rule; M14 uses
    ``False`` so an outstanding reward receivable is cleared before legacy cash.
    """
    integer(amount_kobo, 1)
    integer(legacy_available_kobo)
    remaining = amount_kobo
    legacy = min(remaining, legacy_available_kobo) if legacy_first else 0
    remaining -= legacy
    plan = []
    seen = set()
    for row in entries:
        if not isinstance(row, dict) or set(row) != {'id','available_kobo','account'}:
            raise ValueError('Invalid recovery allocation row')
        ident = integer(row['id'],1,2**63-1)
        available = integer(row['available_kobo'])
        account = row['account']
        identity = (ident, account)
        if identity in seen or account not in ('student_referral_payable','ambassador_payable','ambassador_receivable'):
            raise ValueError('Duplicate recovery source or unknown liability account')
        seen.add(identity)
        take = min(remaining,available)
        if take:
            plan.append({'id':ident,'amount_kobo':take,'account':row['account']})
            remaining -= take
        if not remaining:
            break
    if not legacy_first and remaining:
        legacy = min(remaining, legacy_available_kobo)
        remaining -= legacy
    if remaining:
        raise ValueError('Returned cash exceeds outstanding payout sources')
    return {'legacy_kobo':legacy,'allocations':plan,'allocated_kobo':amount_kobo}


def qualifying_paid_periods(chronology, refunds):
    """Fully refunded periods do not count; missing or excessive refunds fail closed.

    Input history must already be provider/settlement revalidated. This helper
    neither asserts provider completeness nor authorizes cash.
    """
    from .evidence_rules_m13 import chronological
    ordered=chronological(chronology)
    keys={(row['provider'],row['source_id']) for row in ordered}
    if set(refunds)!=keys:raise ValueError('Incomplete refund evidence')
    result=[]
    for row in ordered:
        amount=refunds[(row['provider'],row['source_id'])]
        integer(amount,0,row['gross_kobo'])
        if amount<row['gross_kobo']:result.append(row)
    return result


def achievement_window_periods(chronology, refunds, *, start, end, required, bound_at):
    """Determine qualification from all exact periods in the original frozen window.

    Never reassign a subscriber to a later window after a refund. This rule
    only evaluates the already approved period count, not a new reward policy.
    """
    integer(required,1,120)
    if any(v is None or v.utcoffset() is None for v in (start,end,bound_at)) or start>=end:
        raise ValueError('Invalid achievement qualification window')
    retained=qualifying_paid_periods(chronology,refunds)
    retained=[r for r in retained if start<=r['bank_at']<end and r['bank_at']>=bound_at and r['service_start']>=bound_at]
    if len(retained)<required:return []
    return retained[:required]


def profit_allocation_components(pool_kobo, policy, allocations):
    """Validate explicit owner beneficiary allocations against frozen split.

    No automatic per-person/team distribution formula is inferred. Owner supplies
    exact individual and team portions; the configured aggregate split is enforced.
    """
    p=validate(policy);integer(pool_kobo)
    individual=percent(pool_kobo,p['profit_individual_bps']);team=pool_kobo-individual
    if type(allocations) is not list or len(allocations)>500:raise ValueError('Bounded profit allocations required')
    seen=set();i_total=t_total=0
    for item in allocations:
        if type(item) is not dict or set(item)!={'appointment_id','amount_kobo','individual_kobo','team_kobo'}:
            raise ValueError('Explicit individual and team components are required')
        ident=integer(item['appointment_id'],1,2**63-1);amount=integer(item['amount_kobo'],1)
        i=integer(item['individual_kobo']);t=integer(item['team_kobo'])
        if ident in seen or i+t!=amount:raise ValueError('Duplicate appointment or allocation component mismatch')
        seen.add(ident);i_total+=i;t_total+=t
    if (i_total,t_total)!=(individual,team):raise ValueError('Beneficiary allocations must equal the configured profit pool and split exactly')
    return {'individual_kobo':individual,'team_kobo':team}


# R286-OWNER1 was approved on this local calendar date. Historical liabilities
# are retained; the approval-day boundary is conservatively held for review.
from datetime import datetime, date
from zoneinfo import ZoneInfo
OWNER1_DATE = date(2026, 12, 14)

def legacy_pool_period(at, *, end=False):
    if not isinstance(at,datetime) or at.utcoffset() is None:
        raise ValueError('Aware financial period required')
    local=at.astimezone(ZoneInfo('Africa/Lagos'))
    cutoff=datetime.combine(OWNER1_DATE,datetime.min.time(),tzinfo=local.tzinfo)
    return local<=cutoff if end else local<cutoff


def university_monthly_profit_preview(*, settled_revenue_kobo, refunds_kobo,
        commissions_kobo, attributable_cost_kobo, allocated_shared_cost_kobo,
        taxes_kobo, approved_reserve_kobo):
    """Integer-kobo calculation only. No authority, no attribution or ledger writes.
    Inputs must be independently reconciled and mutually exclusive; reserve
    cannot be assumed from an illustrative percentage. No payout activation.
    """
    values=(settled_revenue_kobo,refunds_kobo,commissions_kobo,attributable_cost_kobo,
            allocated_shared_cost_kobo,taxes_kobo,approved_reserve_kobo)
    for n in values:integer(n,0,10**15)
    # Prior-period refunds may legitimately exceed current-period receipts.
    net=settled_revenue_kobo-sum(values[1:-1])
    return {'eligible_net_profit_kobo':net,**profit_pool(net,approved_reserve_kobo,2500)}
