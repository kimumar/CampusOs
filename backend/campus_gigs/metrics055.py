"""Pure recruitment telemetry: missing evidence is not zero, counters are not distinct jobs."""
from collections import Counter

def recovery_metrics(details):
    details = details or {}
    counts = details.get('counters') or {}
    selected = counts.get('selected')
    assessed = counts.get('assessed_candidates047')
    return {'selected': selected, 'assessed': assessed,
            'unassessed': max(0, selected-assessed) if type(selected) is int and type(assessed) is int else None,
            'matched': counts.get('recovery_matched'), 'publications': counts.get('published'),
            'errors': counts.get('source_errors'), 'policy': details.get('policy047'),
            'by_reason': counts.get('reason_metrics055', {}), 'outcomes':counts.get('outcomes055j',{})}

def partial_reasons(result):
    paths = [('ingestion', 'counters', 'failed_sources'), ('independent_recovery','failed'),
             ('independent_recovery','source_errors'), ('independent_recovery','no_progress_r101'), ('recovery_continuation047','failed'),
             ('recovery_continuation047','source_errors'), ('recovery_continuation047','no_progress_r101'), ('sanitation','errors'),
             ('source_approval','failed'), ('source_approval','deferred_scan'), ('source_approval','cleanup_deferred'), ('discovery','employer_expansion055j','errors'), ('search','employer_expansion055j','errors')]
    out = {}
    for path in paths:
        value = result
        for key in path:
            value = value.get(key) if isinstance(value,dict) else None
        if type(value) in (int,bool) and value > 0: out['.'.join(path)] = int(value)
    return out

def reason_totals(attempts):
    totals = {}
    for attempt in attempts:
        for reason, counts in (attempt.get('reason_metrics055') or {}).items():
            row = totals.setdefault(reason, Counter())
            for key in ('selected','assessed'):
                value = counts.get(key,0)
                if type(value) is int and value >= 0: row[key] += value
    return {k:dict(v) for k,v in totals.items()}


def inventory_snapshot(a):
    keys=('active_qualifying_distinct','active_paid_distinct','active_unpaid_remote','active_compensation_undisclosed')
    return {k:a[k] for k in keys if type(a.get(k)) is int and a[k]>=0}

def observed_trend(samples):
    # Ordered observed snapshots, not event counters. Never infer missed cycles or expiry causes.
    rows=[(stamp,counts['active_qualifying_distinct']) for stamp,counts in samples if type(counts.get('active_qualifying_distinct')) is int and counts['active_qualifying_distinct']>=0]
    if not rows:return {'samples':0,'change':None}
    return {'samples':len(rows),'first_at':rows[0][0],'last_at':rows[-1][0],'first':rows[0][1],'last':rows[-1][1],'change':rows[-1][1]-rows[0][1] if len(rows)>1 else None}


# Dashboard projections only. Do not use these to authorize publication or allocate compute.
DASHBOARD_LIMIT = 10000
HISTORY_LIMIT = 2000
HOLD_LIMIT = 5000
ROLE_TYPES = ('entry_level','internship','freelance','part_time','short_contract','full_time')


def measured(value):
    return value if type(value) is int and value >= 0 else None


def mapping(value):
    return value if isinstance(value,dict) else {}


def bounded_inventory(rows, canonical, limit=DASHBOARD_LIMIT):
    """Rows in stable PK order from current publication_catalogue, limit + 1.
    Canonical URL identity is not proof of distinct employers or vacancies across providers.
    """
    if type(limit) is not int or not 1<=limit<=DASHBOARD_LIMIT:raise ValueError('Invalid inventory review limit')
    from urllib.parse import urlsplit
    ids=[];seen=set();invalid=0;duplicates=0;counts=Counter();roles=Counter();sources=Counter();statuses=Counter();arrangements=Counter();examined=0;truncated=False
    for row in rows:
        if examined>=limit:truncated=True;break
        examined+=1
        try:
            parsed=urlsplit(row['application_url'])
            key=canonical(row['application_url']) if parsed.scheme=='https' and parsed.hostname and not parsed.username and not parsed.password and parsed.port in (None,443) and parsed.path.strip('/') else None
        except (ValueError,TypeError):key=None
        if not key:invalid+=1;continue
        if key in seen:duplicates+=1;continue
        seen.add(key);ids.append(row['pk']);sources[str(row['source_id'])]+=1
        statuses[row['nigeria_eligibility_status']]+=1;arrangements[row['arrangement']]+=1
        assessment=mapping(row.get('assessment'));facts=mapping(assessment.get('student_work_r242'))
        types=facts.get('role_types');conflicts=facts.get('conflicts')
        labels={t for t in ROLE_TYPES if isinstance(types,list) and t in types}
        if isinstance(types,list) and isinstance(conflicts,list) and not conflicts and (labels or facts.get('flexibility')=='flexible'):
            counts['role_evidence_present']+=1
            roles.update(labels)
            if labels & {'entry_level','internship','freelance','part_time','short_contract'} or facts.get('flexibility')=='flexible':counts['student_friendly_explicit']+=1
        else:counts['role_evidence_unknown_or_conflicting']+=1
        if mapping(assessment.get('dimensions')).get('beginner')=='supported':counts['beginner_supported']+=1
        if isinstance(row.get('citation'),str) and row['citation']:counts['stored_optional_citation']+=1
    return {'ids':ids,'examined':examined,'truncated':truncated,'duplicate_rows':duplicates,'invalid_rows':invalid,
            'sources':dict(sources),'statuses':dict(statuses),'arrangements':dict(arrangements),
            'roles':{k:roles[k] for k in ROLE_TYPES},'evidence':{k:counts[k] for k in ('role_evidence_present','role_evidence_unknown_or_conflicting','student_friendly_explicit','beginner_supported','stored_optional_citation')}}


def backlog_visibility(details):
    d=mapping(details);c=mapping(d.get('counters'))
    fields={'scanned':'scan_rows_r101','scan_scope_records':'unreviewed_scan_scope_r101','actionable_in_window':'eligible_backlog047','selected':'selected','attempted_candidates':'attempted_candidates','assessed':'assessed_candidates047','qualified_publication_events':'publish','publication_events':'published','source_errors':'source_errors','recently_assessed_skipped':'recently_assessed_r81','cooldown_skipped':'unchanged_hold_cooldown_r81','source_attempts':'sources_attempted','unattempted_selected':'unattempted_selected','matched':'recovery_matched'}
    out={name:measured(c.get(key)) for name,key in fields.items()}
    out['committed_cursor']=measured(d.get('scan_cursor_r101'))
    out['full_window']=bool(c['scan_more_r101']) if type(c.get('scan_more_r101')) is int and c['scan_more_r101'] in (0,1) else None
    # Retry attempts cannot be reconstructed from selected/assessed counts. Only show recorded counters.
    out['reattempted_with_prior_attempt_24h']=measured(c.get('reattempted_with_prior_attempt_24h_r243'))
    return out


def optional_meter(enabled, day, window, reserved, reservation_seconds):
    """Existing UTC-day reservation meter, not model calls or actual elapsed seconds."""
    value=measured(reserved) if type(window) is int and window==day else None
    if value is not None and (type(reservation_seconds) is not int or reservation_seconds<=0 or value%reservation_seconds):value=None
    return {'configuration':'enabled (admission still required)' if enabled else 'disabled',
            'reserved_seconds':value,'reservation_count':value//reservation_seconds if value is not None else None,
            'actual_attempts':None,'actual_elapsed_seconds':None,'actual_cost':None}
