"""Conservative security lifecycle rules; no automatic account penalties."""
import re

def can_retire_key(registrations,active):
    return type(registrations) is int and type(active) is int and registrations>0 and active==0

def generated_alias(alias):
    return isinstance(alias,str) and re.fullmatch(r'campuswalk_055f_[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}',alias) is not None

def retirement_plan(stored, groups, previous=None, target_index=None):
    # A current active counterpart and equal recorded ownership are mandatory.
    covered=set();links={};previous=previous or {}
    for group in groups:
        if not group or group[0] not in stored:continue
        owner=stored[group[0]]
        covered.update(d for d in group if d in stored and stored[d]==owner)
        if target_index is not None:
            old=group[target_index]
            if old in stored and stored[old]==owner and old!=group[0]:links[old]=group[0]
    # Previously retired digests remain in the ledger. Follow only audited,
    # same-owner links to a current covered digest; reject loops and gaps.
    for old in previous:
        if old not in stored:continue
        path=set();cur=old
        while cur not in covered and cur in previous and cur not in path and len(path)<len(previous):
            path.add(cur);nxt=previous[cur]
            if nxt not in stored or stored[nxt]!=stored[old]:break
            cur=nxt
        if cur in covered:covered.update(path)
    return len(set(stored)-covered),links

def retirement_coverage(stored,groups):return retirement_plan(stored,groups)[0]

def allowed_key_set(previous,retired,current):
    if set(retired).intersection(current):raise ValueError('Retired trial key configured; remove it from the runtime configuration')
    if not set(previous).issubset(current):raise ValueError('Historical trial key unavailable; restore configured overlap before processing trials')
    return sorted(set(current))

def escalate(score,status):
    return status in ('open','reviewing') and score>=8
