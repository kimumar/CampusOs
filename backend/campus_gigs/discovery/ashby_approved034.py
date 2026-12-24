"""Read-only Ashby official public board adapter. Does not publish opportunities.

Board slugs must be explicitly reviewed/configured. No arbitrary URL requests.
"""
import json
import re
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
from html import unescape
from html import unescape

def plain(value, limit=5000):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", unescape(str(value or "")))).strip()[:limit]

MAX_BYTES=6_000_000
MAX_JOBS=500

def endpoint(board):
    if not isinstance(board,str) or not re.fullmatch(r'[A-Za-z0-9_-]{2,80}',board):
        raise ValueError('Invalid Ashby board identifier')
    return 'https://api.ashbyhq.com/posting-api/job-board/'+quote(board)

def fetch(board,opener=urlopen):
    url=endpoint(board)
    if opener is urlopen:
        from campus_gigs.safety036 import Transport
        return json.loads(Transport({'api.ashbyhq.com'},budget=3,max_bytes=MAX_BYTES).get(url))
    req=Request(url,headers={'User-Agent':'CampusWalkJobDiscovery/0.1 (read-only official feed)','Accept':'application/json'})
    with opener(req,timeout=15) as response:
        data=response.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:raise ValueError('Oversized Ashby response')
    return json.loads(data.decode('utf-8'))

def normalize(source,payload):
    if not isinstance(payload,dict) or not isinstance(payload.get('jobs'),list):
        raise ValueError('Invalid Ashby jobs response')
    result=[]
    for job in payload['jobs'][:MAX_JOBS]:
        if not isinstance(job,dict) or job.get('isListed') is False:continue
        title=plain(job.get('title'),240)
        url=str(job.get('jobUrl') or job.get('applyUrl') or '')
        parsed=urlsplit(url)
        if parsed.scheme!='https' or not parsed.hostname or not title:continue
        # Require official Ashby-hosted job URL. No potentially dangerous user URLs.
        if parsed.hostname!='jobs.ashbyhq.com':continue
        jid=str(job.get('id') or url)[:160]
        location=plain(job.get('location') or '',160)
        description=plain(job.get('descriptionPlain') or job.get('descriptionHtml') or '',10000)
        result.append({'source':source['name'],'provider':'ashby','source_id':jid,'title':title,
                       'employer':source['employer'],'location':location,'description':'',
                       '_screening_description':description,'workplace_type':str(job.get('workplaceType') or '').lower(),
                       'application_url':url,'paid_confirmed':False,'nigeria_eligible':False,
                       'undergraduate_eligible':False,'review_required':True,'reuse_approved':False,
                       'source_link_only':True})
    return result

def collect_approved(config,fetcher=fetch):
    sources=[s for s in config.get('sources',[]) if s.get('provider')=='ashby' and s.get('approved_for_discovery')]
    if len(sources)>80:raise ValueError('Too many boards')
    result={'candidates':[],'boards_checked':0,'errors':[]};seen=set()
    for source in sources:
        try:
            board=source['board'];endpoint(board)
            payload=fetcher(board)
            result['boards_checked']+=1
            for item in normalize(source,payload):
                key=(item['source'],item['source_id'])
                if key not in seen:
                    seen.add(key);result['candidates'].append(item)
        except (KeyError,ValueError,TypeError,TimeoutError,OSError,json.JSONDecodeError) as e:
            result['errors'].append({'source':str(source.get('name','unknown')),'reason':str(e)[:200]})
    return result
