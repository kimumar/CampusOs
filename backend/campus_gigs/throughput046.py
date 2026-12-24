"""Bounded throughput policy. Public feed budgets only; paid search caps unchanged."""
def limits(primary, requested, sources):
    critical=primary<250
    shortage=primary<1000
    return {'sources':min(100,max(sources,80 if critical else 60 if shortage else sources)),
            'requests':3000,'seconds':1200,
            'per_source':min(100,max(requested,80 if shortage else requested))}

def source_priority(source, attempt, now, active_yield):
    last=(attempt.finished_at or attempt.started_at) if attempt else source.last_success
    age=max(0,(now-last).total_seconds()/3600) if last else 10000
    # New boards first; aging dominates bounded yield. No permanently starved board.
    return (0 if not attempt and not source.last_success else 1,
            -(age+min(24,max(0,active_yield))),source.pk)


def fresh_observation(previous, current_hash, now, allow_potential):
    """Reuse only recent verification of identical ATS observation; never advance freshness."""
    from datetime import timedelta
    if not previous or not previous.get('active') or previous.get('reported_closed'):return False
    if previous.get('deadline') and previous['deadline']<=now:return False
    if not allow_potential and previous.get('nigeria_eligibility_status')=='potential':return False
    evidence=previous.get('verification036__evidence') or {}
    observed=previous.get('verification036__observed_at');verified=previous.get('last_verified')
    return bool(evidence.get('http_verified') is True and evidence.get('feed_observation046b')==current_hash and observed and verified and now-timedelta(hours=6)<=observed<=now and now-timedelta(hours=6)<=verified<=now)
