"""Read-only, non-financial projections of existing outreach evidence."""
from datetime import timedelta


def _count(value):
    if type(value) is not int or value < 0:
        raise ValueError('Nonnegative integer evidence required')
    return value


def summarize_outreach(rows):
    """One aggregate row per registered department, not per participant."""
    result = []
    seen = set()
    for row in rows:
        key = row['department_code']
        if not isinstance(key, str) or not key or key in seen:
            raise ValueError('Duplicate or invalid department')
        seen.add(key)
        events, checkins, participants = map(_count, (row['events'], row['checkins'], row['participants']))
        if participants > checkins or (events == 0 and checkins):
            raise ValueError('Inconsistent outreach evidence')
        result.append({'department_code':key, 'department':row['department'],
                       'events':events, 'checkins':checkins, 'participants':participants})
    return result


def anonymous_ranking(rows, *, minimum_population=5, limit=20):
    """Ranks active ambassadors on nonfinancial, consented event evidence only.

    No identifiers leave the function. Competition rank preserves ties; ties at
    the cutoff are summarized with their multiplicity rather than arbitrary IDs.
    """
    if type(minimum_population) is not int or minimum_population < 5 or type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError('Unsafe ranking bounds')
    counts = {}
    seen = set()
    for row in rows:
        key = row['member']
        if key in seen:
            raise ValueError('Duplicate ambassador')
        seen.add(key)
        events, checkins = _count(row['events']), _count(row['checkins'])
        if events == 0 and checkins:
            raise ValueError('Inconsistent ranking evidence')
        if events:
            counts[(events, checkins)] = counts.get((events, checkins), 0) + 1
    # Suppress small cohorts and small active participation groups.
    participants = sum(counts.values())
    if len(seen) < minimum_population or participants < minimum_population:
        return {'suppressed': True, 'ranks': []}
    rank = 1
    result = []
    for (events, checkins), size in sorted(counts.items(), reverse=True):
        if rank > limit:
            break
        result.append({'rank': rank, 'events': events, 'checkins': checkins, 'tied': size})
        rank += size
    return {'suppressed': False, 'ranks': result}


def retention_window(joined_at, day, as_of):
    """Exact elapsed-day window; only mature cohorts can enter a denominator."""
    if day not in (7, 30) or any(v.utcoffset() is None for v in (joined_at, as_of)):
        raise ValueError('Aware dates and D7/D30 required')
    start = joined_at + timedelta(days=day)
    end = start + timedelta(days=1)
    return (start, end) if end <= as_of else None


def retention_summary(mature, observable, returned):
    mature, observable, returned = map(_count, (mature, observable, returned))
    if not returned <= observable <= mature:
        raise ValueError('Inconsistent retention evidence')
    return {'mature':mature, 'observable':observable, 'returned':returned,
            'unknown':mature-observable,
            'percent':round(100*returned/observable,2) if observable else None}


def renewal_outcome(history, refunds, as_of, joined_at):
    """30-day renewal of first locally verified, retained post-attribution period.

    The caller must validate provider/settlement/refund evidence. This is not a
    provider-wide completeness claim and does not grant access or commission.
    """
    if any(v.utcoffset() is None for v in (as_of,joined_at)):
        raise ValueError('Aware dates required')
    if len(history)>1200:
        raise ValueError('History bound exceeded')
    keys=set(); previous_end=None; retained=[]
    for row in sorted(history,key=lambda x:x['service_start']):
        key=(row['provider'],row['source_id']);a,b,paid=(row[k] for k in ('service_start','service_end','bank_at'))
        if key not in refunds or type(row['source_id']) is not int or row['source_id']<=0 or key in keys or row['provider'] not in ('paystack','google','opay') or any(x.utcoffset() is None for x in (a,b,paid)) or a>=b or paid>as_of or previous_end is not None and a<previous_end:
            raise ValueError('Invalid or future settlement history')
        keys.add(key);previous_end=b
        gross=_count(row['gross_kobo']);refund=_count(refunds[key]);net=_count(row['net_kobo'])
        if gross==0 or not 0<net<=gross or refund>gross:raise ValueError('Invalid settlement/refund amount')
        if refund<gross and a>=joined_at and paid>=joined_at:retained.append(row)
    if keys!=set(refunds):raise ValueError('Refund evidence mismatch')
    if not retained:return 'no_retained_period'
    deadline=retained[0]['service_end']+timedelta(days=30)
    if as_of<deadline:return 'immature'
    return 'renewed' if any(r['service_start']<=deadline and r['bank_at']<=deadline for r in retained[1:]) else 'no_recorded_renewal'


def renewal_summary(outcomes):
    keys=('renewed','no_recorded_renewal','immature','no_retained_period','unknown')
    counts=dict.fromkeys(keys,0)
    for item in outcomes:
        if item not in counts:raise ValueError('Unexpected renewal classification')
        counts[item]+=1
    mature=counts['renewed']+counts['no_recorded_renewal']
    return {**counts,'reviewed_accounts':sum(counts.values()),'mature':mature,
            'percent':round(100*counts['renewed']/mature,2) if mature else None,
            'recorded_nonrenewal_percent':round(100*counts['no_recorded_renewal']/mature,2) if mature else None,
            'evidence_coverage_percent':round(100*(sum(counts.values())-counts['unknown'])/sum(counts.values()),2) if sum(counts.values()) else None}
