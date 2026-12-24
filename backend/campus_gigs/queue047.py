"""Policy-versioned evidence, bounded adaptive allocation and fair source queues.
Derived flags are deliberately non-authoritative: publication still uses engine036.
"""
from collections import Counter
from .semantics047 import assess, derived, VERSION, student_work_facts

PRIORITY={'evidence_sufficient':0,'pay_unconfirmed':1,'compensation_conflict':4,'unclassified_legacy':2,
          'beginner_evidence_missing':3,'work_arrangement_unproven':4,'work_arrangement_conflict':4,
          'remote_nigeria_eligibility_unproven':5,'unpaid_nigeria_unconfirmed':5,
          'permission_or_description_missing':3,'work_authorization_uncertain':5,
          'restricted_geography_requires_review':6,'invalid_deadline':6,
          'source_indexing_permission_pending':8}

def prioritize_rows(rows,pending,budget):
    # Interleave high-confidence recovery with ordinary cursor rotation. Keep ordinary order.
    if not pending or budget<4:return rows
    indexed=list(enumerate(rows)); candidates=[(i,r) for i,r in indexed if r['source_id'] in pending]
    def student_priority(row):
        facts=student_work_facts(row,row.get('_screening_description',''))
        return int(bool(set(facts['role_types']) & {'internship','freelance','part_time','entry_level','short_contract'}) and not facts['conflicts'])
    candidates.sort(key=lambda x:(PRIORITY.get(pending[x[1]['source_id']],9),-student_priority(x[1]),x[0]))
    promoted=candidates[:max(1,min(20,budget//4))];ids={i for i,_ in promoted}
    # Use a prefix only; the engine must not advance its normal cursor past promoted IDs.
    # Caller can distinguish promoted rows using the marker (not part of observation hash).
    return [{**r,'_priority_recovery047':True} for _,r in promoted]+[r for i,r in indexed if i not in ids]


def ordered_recovery(rows, recovery_ids):
    # Preserve the selected priority order across provider retrieval; an unordered
    # legacy set keeps feed order for compatibility. No new candidate is admitted.
    if isinstance(recovery_ids, (set, frozenset)):
        return [r for r in rows if r['source_id'] in recovery_ids]
    rank = {ident: i for i, ident in reversed(list(enumerate(recovery_ids)))}
    return sorted((r for r in rows if r['source_id'] in rank), key=lambda r:rank[r['source_id']])

def adaptive_limits(primary,requested,sources):
    # Public feed/link requests only. Search provider paid-credit caps are untouched.
    critical=primary<250;short=primary<1000
    return {'sources':min(240,max(sources,180 if critical else 150 if short else 100)),
            'requests':3000,'seconds':1800 if short else 1200,
            'per_source':min(100,max(requested,60 if short else 40))}


def source_rank(source,attempt,now,active_yield):
    last=(attempt.finished_at or attempt.started_at) if attempt else source.last_success
    age=max(0,(now-last).total_seconds()/3600) if last else 1000
    data=(getattr(attempt,'details',None) or {})
    # New/reactivated yield per actual request; re-verification is not growth.
    efficiency=min(20,20*data.get('new_primary',0)/max(1,data.get('requests',1)))
    duplicate_penalty=min(8,8*max(0,data.get('duplicate',0))/max(1,data.get('raw',0)))
    failure_penalty=4 if getattr(attempt,'status',None)=='failed' else 0
    return (0 if not attempt and not source.last_success else 1,-(age+efficiency+min(8,active_yield/5)-duplicate_penalty-failure_penalty),source.pk)


def dimensions(row,decision,reason,meta,status):
    a=assess(row,row.get('_screening_description',''))
    dim={'beginner':a['beginner'],'arrangement':'conflict' if a['nonremote_conflict'] and a['remote_signal'] else 'supported' if a['remote_signal'] or meta.get('arrangement') or str(row.get('workplace_type','')).lower() in ('remote','fully remote','onsite','hybrid') else 'unresolved',
         'geography':status if status in ('confirmed','potential','excluded') else 'unresolved',
         'compensation':'paid' if meta.get('paid_confirmed') else 'unpaid' if meta.get('pay')=='Unpaid' or a['foreign_unpaid'] else 'undisclosed_or_unresolved',
         'permission':'unresolved' if reason in ('permission_or_description_missing','source_indexing_permission_pending') else 'approved_source',
         'availability':'closed' if reason in ('closed_application','provider_listing_unavailable','expired_deadline') else 'verified' if decision=='publish' else 'unresolved'}
    if decision=='publish':dim['beginner']='experience_not_stated' if meta.get('experience_not_stated_r82') else 'supported'
    if reason in ('senior_title','experience_over_two_years','beginner_explicitly_excluded'):dim['beginner']='excluded'
    if reason=='work_arrangement_conflict':dim['arrangement']='conflict'
    if reason=='compensation_conflict':dim['compensation']='conflict'
    return {'version':VERSION,'dimensions':dim,'signals':a['beginner_signals'],'remote_languages':a['remote_languages'],'global_languages':a['global_languages'],'decision':decision,'reason':reason,'student_work_r242':student_work_facts(row,row.get('_screening_description',''))}


def recommend(backlog,counters):
    count=Counter({x['reason']:x['count'] for x in backlog.get('reasons',[])})
    actions=[]
    if count['beginner_evidence_missing']>0:actions.append('contextual_experience_assessment')
    if sum(count[k] for k in ('pay_unconfirmed','unclassified_legacy','evidence_sufficient')):actions.append('priority_policy_reassessment')
    if count['work_arrangement_unproven']+count['remote_nigeria_eligibility_unproven']>0:actions.append('targeted_arrangement_and_geography_evidence')
    if counters.get('deferred_budget',0)>20:actions.append('rotate_unprocessed_vacancies')
    if counters.get('raw',0)<500 or counters.get('duplicate',0)>counters.get('new_primary',0):actions.append('expand_high_yield_employer_sources')
    return actions


def cycle_plan(backlog,counters,primary):
    """Bounded autonomous resource allocation. Total recovery allowance never grows
    because of a backlog; it is redistributed between two independent passes."""
    counts=Counter({x['reason']:x['count'] for x in backlog.get('reasons',[])})
    recoverable=sum(counts[k] for k in PRIORITY)
    urgent=counts['pay_unconfirmed']+counts['unclassified_legacy']+counts['evidence_sufficient']
    backlog_pressure=recoverable>=500 or urgent>=100
    pre=800 if backlog_pressure else 400
    # If new discovery is very productive, protect the ingestion stage while retaining recovery.
    if counters.get('new_primary',0)>=100:pre=min(pre,600)
    # When raw yield is stagnant and duplicate pressure high, reserve more of the
    # recovery budget for the later pass after new sources have been ingested.
    if counters.get('duplicate',0)>max(50,3*counters.get('new_primary',0)):
        pre=min(pre,600)
    if urgent>=500 and counters.get('deferred_budget',0)<100:
        pre=max(pre,800)
    return {'pre_requests':pre,'post_requests':1600-pre,'pre_seconds':300 if backlog_pressure else 180,
            'post_seconds':600 if backlog_pressure else 360,'pre_sources':75 if backlog_pressure else 35,
            'post_sources':125 if backlog_pressure else 65,'recovery_backlog':recoverable,
            'post_enabled':primary<1000 or recoverable>0,'backlog_pressure':backlog_pressure}
