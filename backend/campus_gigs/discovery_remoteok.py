"""Conservative Remote OK public API job-link indexing (attribution required).

Country-agnostic remote jobs are not assumed Nigeria-eligible. Descriptions are
used only in memory, and original Remote OK URLs are used for applications.
"""
import json
import re
from html import unescape
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from .auto_rules import explicitly_excludes_nigeria

API = 'https://remoteok.com/api'
MAX_BYTES = 5_000_000


def plain(s):
    return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()[:10000]


def fetch(url=API, opener=urlopen):
    if urlparse(url).hostname != 'remoteok.com' or urlparse(url).scheme != 'https' or urlparse(url).path != '/api':
        raise ValueError('Unexpected Remote OK URL')
    if opener is urlopen:
        from campus_gigs.safety036 import Transport
        return json.loads(Transport({'remoteok.com'},budget=3,max_bytes=MAX_BYTES).get(url))
    req=Request(url, headers={'User-Agent':'CampusWalk/1.0 (+https://github.com/kimumar/CampusOs)', 'Accept':'application/json'})
    with opener(req, timeout=22) as r:
        raw=r.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES: raise ValueError('Remote OK response exceeds safety limit')
        return json.loads(raw.decode('utf-8'))


def normalize(raw):
    if not isinstance(raw,dict) or not raw.get('id'):return None
    title=plain(raw.get('position'))[:240]
    employer=plain(raw.get('company'))[:200]
    location=plain(raw.get('location'))[:250]
    desc=plain(raw.get('description'))
    url=str(raw.get('url') or '')
    parsed=urlparse(url)
    if parsed.scheme!='https' or parsed.hostname not in ('remoteok.com','www.remoteok.com') or not title or not employer or not desc:return None
    # Crucially do not infer Nigeria eligibility from absence of a region.
    if not re.search(r'\b(nigeria|africa|worldwide|anywhere|global)\b',location,re.I):return None
    if explicitly_excludes_nigeria(desc,location):return None
    return {'source':'Remote OK public jobs API','source_id':str(raw['id'])[:160],
            'title':title,'employer':employer,'description':desc,'location':'Remote, Nigeria eligible',
            'workplace_type':'remote','application_url':url,'paid_evidence':bool(raw.get('salary_min') or raw.get('salary_max')),
            'attribution':'Remote OK','provider':'remoteok'}


def collect(fetcher=fetch):
    out={'candidates':[],'excluded':[],'errors':[]}
    try:
        data=fetcher()
        if not isinstance(data,list): raise ValueError('Invalid Remote OK response')
        seen=set()
        for raw in data[:600]:
            if not isinstance(raw,dict) or not raw.get('id'):continue
            if explicitly_excludes_nigeria(plain(raw.get('description')),plain(raw.get('location'))):
                out['excluded'].append({'source_id':str(raw['id'])[:160]})
            item=normalize(raw)
            if item and item['source_id'] not in seen:
                seen.add(item['source_id']);out['candidates'].append(item)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        out['errors'].append(str(exc)[:250])
    return out
