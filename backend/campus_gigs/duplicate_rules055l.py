import re,unicodedata
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
TRACKING={'utm_source','utm_medium','utm_campaign','utm_content','utm_term','gclid','fbclid'}
def canonical_application(value):
    try:
        p=urlsplit(value)
        if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443):return ''
        pairs=[(k,v) for k,v in parse_qsl(p.query,keep_blank_values=True,max_num_fields=50) if k.casefold() not in TRACKING]
        if not p.path or p.path=='/':return ''
        # Preserve job-specific parameters, path case, ordering and trailing slash.
        return urlunsplit(('https',p.hostname.lower(),p.path,urlencode(pairs),''))
    except (ValueError,TypeError):return ''
def label(value):return ' '.join(re.findall(r'\w+',unicodedata.normalize('NFKC',str(value)).casefold()))
def identity(row):
    url=canonical_application(row['application_url']);employer=label(row['employer']);title=label(row['title'])
    return (url,employer,title,row['arrangement'],row['state']) if url and employer and title else None


def possible_identity(row):
    """Candidate only: equal labels are not proof of a shared vacancy.
    Retain exact arrangement and local city/state; do not infer employers or
    strip seniority/level from titles. No candidate is automatically hidden.
    """
    url=canonical_application(row.get('application_url'))
    employer=label(row.get('employer') or '')
    title=label(row.get('title') or '')
    arrangement=row.get('arrangement')
    state=label(row.get('state') or '')
    city=label(row.get('city') or '')
    if not url or not employer or not title or arrangement not in {'remote','onsite','hybrid'}:return None
    if arrangement!='remote' and (not state or not city):return None
    return employer,title,arrangement,state,city


def review_groups(rows,limit=100):
    """Bounded by caller's inventory; return exact and potential groups separately."""
    if type(limit) is not int or not 1<=limit<=1000:raise ValueError('Invalid review limit')
    exact={};possible={};examined=0
    for row in rows:
        examined+=1
        key=identity(row)
        if key:exact.setdefault(key,[]).append(row)
        key=possible_identity(row)
        if key:possible.setdefault(key,[]).append(row)
    def group(members):
        return {'job_ids':[r['pk'] for r in members[:100]], 'sources':len({r['source_id'] for r in members}), 'members':len(members)}
    confirmed=[group(m) for m in exact.values() if len({r['source_id'] for r in m})>1]
    # Different URLs and multiple sources, but do not suggest that two jobs
    # with similar names are interchangeable or that the links are equivalent.
    candidates=[group(m) for m in possible.values() if len({r['source_id'] for r in m})>1 and len({canonical_application(r['application_url']) for r in m})>1]
    return {'examined':examined,'groups':len(confirmed),'review':confirmed[:limit], 'truncated':len(confirmed)>limit,
            'possible_groups':len(candidates),'possible_review':candidates[:limit],'possible_truncated':len(candidates)>limit}
