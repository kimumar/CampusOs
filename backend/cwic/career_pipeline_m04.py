"""Bounded discovery ordering. Candidate discovery is not approval or publication."""
from campus_gigs.duplicate_rules055l import canonical_application

MAX_SCAN = 1000
WRITE_BATCH = 100


def prioritize_candidates(rows, known, permitted, limit=WRITE_BATCH):
    """Admit unseen and repair-needed links first; never widen publisher scope.

    known maps canonical URLs to priority 1 (needs evidence repair) or 2
    (already tracked). Fresh candidates receive priority 0.
    """
    if type(limit) is not int or not 1 <= limit <= WRITE_BATCH:
        raise ValueError('Invalid candidate batch')
    unique = {}
    for row in rows[:MAX_SCAN]:
        raw = row.get('source_url')
        if not isinstance(raw, str) or not permitted(raw):
            continue
        canonical = canonical_application(raw) or raw
        if not permitted(canonical) or canonical in unique:
            continue
        unique[canonical] = dict(row, source_url=canonical)
    ordered = sorted(unique, key=lambda url: known.get(url, 0))
    # Known, fully tracked rows are revalidated by the separate evidence worker.
    eligible = [url for url in ordered if known.get(url, 0) < 2]
    return [unique[url] for url in eligible[:limit]], {
        'scanned_distinct': len(unique), 'already_tracked': len(ordered)-len(eligible),
        'deferred_candidates': max(0, len(eligible)-limit),
    }


def bounded_batch(due, normal=5):
    if type(due) is not int or due < 0 or type(normal) is not int or not 1 <= normal <= 10:
        raise ValueError('Invalid backlog')
    return min(10, max(normal, due))


def verification_quota(limit):
    if type(limit) is not int or not 1<=limit<=10:raise ValueError('Invalid verification batch')
    return (max(1,limit*2//3), limit-max(1,limit*2//3))


OPPORTUNITY_CATEGORIES = frozenset(('scholarship','fellowship','grant','hackathon','competition','certification','exchange','research','conference','entrepreneurship','innovation','academic_development'))

def catalogue_filters(query='', category=''):
    if not isinstance(query,str) or not isinstance(category,str) or len(query)>100 or len(category)>40:
        raise ValueError('Invalid opportunity filter')
    query=' '.join(query.split())
    if any(ord(c)<32 and not c.isspace() for c in query):raise ValueError('Invalid opportunity query')
    if category and category not in OPPORTUNITY_CATEGORIES:raise ValueError('Unknown opportunity category')
    return query,category


CONFIGURED_FEED_ORIGIN='https://campuswalk.invalid/configured-opportunity-feed-r137'

def configured_feeds(raw=None):
    """Validate the whole explicit owner configuration; no partial authorization."""
    import json, os
    from .source_fetch051 import validate_url
    try:
        configs=json.loads(os.environ.get('CW_OPPORTUNITY_FEEDS','[]') if raw is None else raw)
        if not isinstance(configs,list) or len(configs)>20:raise ValueError('Invalid source inventory')
        result={}
        for cfg in configs:
            if not isinstance(cfg,dict) or not isinstance(cfg.get('hosts'),list) or not 1<=len(cfg['hosts'])<=20 or not all(isinstance(h,str) and h and h==h.lower() for h in cfg['hosts']):raise ValueError('Invalid hosts')
            url=cfg.get('url');validate_url(url,set(cfg['hosts']))
            if len(url)>1000 or url in result:raise ValueError('Invalid or duplicate feed')
            result[url]=sorted(set(cfg['hosts']))
        return result
    except (ValueError,TypeError,KeyError,AttributeError):raise ValueError('Invalid owner feed configuration') from None

def current_configured_feeds():
    try:return configured_feeds()
    except ValueError:return {}
