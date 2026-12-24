"""Deterministic student ecosystem safeguards, no I/O."""
import hashlib,json

def catalogue_review(rows, active_ids):
    """Bind explicit removals to the exact validated catalogue and current active set."""
    active=set(active_ids)
    missing=sorted(active-{r['tool_id'] for r in rows if r['active']})
    digest=hashlib.sha256(json.dumps({'rows':sorted(rows,key=lambda r:r['tool_id']),'active':sorted(active)},sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
    return missing,digest

def circle_reason(department,university,own_department,own_university):
    return ('Same department' if department==own_department else 'Approved compatible department') + (' · Your university' if university==own_university else ' · Cross-university')
