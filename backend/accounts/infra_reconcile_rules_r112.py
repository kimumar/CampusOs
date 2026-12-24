"""Integer-kobo accounting. No implicit invoice/ledger overlap or credit restoration."""
from .infra_budget_rules_r96 import budget, CAP


def reconcile(actual, committed, reserved, projected, recorded, ledger_overlap,
              pending, settled, matched):
    values=(actual,committed,reserved,projected,recorded,ledger_overlap,pending,settled,matched)
    if any(type(x) is not int or not 0<=x<=10**12 for x in values):
        raise ValueError('Invalid reconciled evidence')
    if ledger_overlap>actual or ledger_overlap>recorded or matched>settled or matched>actual:
        raise ValueError('Unsubstantiated overlap')
    # Matched settlements are explicitly included in actual. Unmatched settlements
    # remain additional exposure even if they might already be in the ledger.
    union=actual+recorded-ledger_overlap
    extra=pending+settled-matched
    result=budget(union,committed,reserved+extra,projected+(recorded-ledger_overlap)+extra,0)
    result.update(actual_kobo=actual,recorded_kobo=recorded,ledger_overlap_kobo=ledger_overlap,
                  tracked_pending_kobo=pending,tracked_settled_kobo=settled,
                  matched_settled_kobo=matched,unmatched_settled_kobo=settled-matched,
                  actual_union_kobo=union,cap_kobo=CAP)
    return result


def settlement_keys(keys):
    if not isinstance(keys,(list,tuple)) or len(keys)>1000:
        raise ValueError('Supply up to 1000 matched settlement keys')
    import re
    if any(not isinstance(k,str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,80}',k) for k in keys):
        raise ValueError('Invalid settlement key')
    if len(set(keys))!=len(keys):raise ValueError('Duplicate settlement key')
    return sorted(keys)
