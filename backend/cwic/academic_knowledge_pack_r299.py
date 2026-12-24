"""Offline validation for explicitly reviewed public academic packs. No network or persistence.

The caller must supply an independently approved grant; raw downloaded data cannot
create a grant. Not a runtime ingestion endpoint. Private student materials remain
in the existing account-scoped document service.
"""
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from urllib.parse import urlsplit

MAX_CORE = 10_000_000
MAX_CACHE = 20_000_000
MAX_TOTAL = 50_000_000
MAX_RECORDS = 4096
MAX_TEXT = 2000
PROVIDERS = {
    'wikipedia': ('en.wikipedia.org',),
    'wikidata': ('www.wikidata.org',),
    'openstax': ('openstax.org',),
    'worldbank': ('data.worldbank.org',),
    'un': ('data.un.org',),
    'nigeria': ('www.nigerianstat.gov.ng', 'nigerianstat.gov.ng'),
}
LICENSES = frozenset({'CC0-1.0', 'CC-BY-4.0', 'CC-BY-SA-4.0', 'CC-BY-3.0', 'CC-BY-SA-3.0'})

def timestamp(v):
    if not isinstance(v, str): raise ValueError('timestamp')
    t = datetime.fromisoformat(v.replace('Z', '+00:00'))
    if t.tzinfo is None: raise ValueError('timezone required')
    return t.astimezone(timezone.utc)

def url_ok(url, provider):
    if not isinstance(url, str) or len(url)>500 or any(ord(c)<33 for c in url): return False
    try:
        p=urlsplit(url)
        return (p.scheme=='https' and p.hostname in PROVIDERS.get(provider, ()) and p.port is None and not p.username and not p.password and not p.fragment and bool(p.path.strip('/')))
    except ValueError: return False

def text(v, limit):
    if not isinstance(v, str) or not v.strip() or len(v)>limit or any(ord(c)<32 for c in v): raise ValueError('invalid text')
    return v

def unique_object(pairs):
    result={}
    for k,v in pairs:
        if k in result: raise ValueError('duplicate field')
        result[k]=v
    return result

def admit(raw, grant, now, *, max_bytes=MAX_CORE):
    """Validate exact reviewed bytes; return only public, current, attributed records."""
    if type(max_bytes) is not int or not 0<max_bytes<=MAX_CORE: raise ValueError('invalid budget')
    if not isinstance(raw, bytes) or len(raw)>max_bytes: raise ValueError('pack size')
    if not isinstance(grant,dict) or grant.get('approved') is not True or grant.get('scope')!='public_academic' or grant.get('sha256')!=hashlib.sha256(raw).hexdigest(): raise ValueError('review grant required')
    if not isinstance(now,datetime) or now.tzinfo is None: raise ValueError('trusted time required')
    if timestamp(grant['reviewed_at'])>now or timestamp(grant['expires_at'])<=now or timestamp(grant['reviewed_at'])>=timestamp(grant['expires_at']): raise ValueError('stale grant')
    provider=grant.get('provider'); license=grant.get('license'); url=grant.get('source_url')
    if provider not in PROVIDERS or license not in LICENSES or not url_ok(url,provider): raise ValueError('source or license unsupported')
    if not url_ok(grant.get('license_evidence_url'),provider): raise ValueError('source license evidence required')
    data=json.loads(raw,object_pairs_hook=unique_object)
    if not isinstance(data,dict) or set(data)!={'schema','records'} or data['schema']!=1 or not isinstance(data['records'],list) or not 0<len(data['records'])<=MAX_RECORDS: raise ValueError('invalid schema')
    rows=[]; seen=set(); concepts={}; versions=set()
    for r in data['records']:
        if not isinstance(r,dict) or set(r)!={'id','topic','discipline','summary','revision','published_at','attribution'}: raise ValueError('record schema')
        rid=text(r['id'],80);topic=text(r['topic'],100);field=text(r['discipline'],60);summary=text(r['summary'],MAX_TEXT);rev=text(r['revision'],100);author=text(r['attribution'],250)
        if not re.fullmatch(r'[A-Za-z0-9_.:-]+',rid) or rid in seen: raise ValueError('duplicate or invalid id')
        seen.add(rid)
        if timestamp(r['published_at'])>timestamp(grant['reviewed_at']): raise ValueError('future/unreviewed version')
        key=tuple(' '.join(unicodedata.normalize('NFC',v).casefold().split()) for v in (topic,field))
        if key in concepts and concepts[key]!=summary: raise ValueError('conflicting summaries require review')
        concepts[key]=summary
        version=(key,rev,r['published_at'],author)
        if version in versions: continue
        versions.add(version)
        rows.append(dict(r,source_url=url,provider=provider,license=license,license_evidence_url=grant['license_evidence_url'],reviewed_at=grant['reviewed_at'],expires_at=grant['expires_at'],pack_sha256=grant['sha256']))
    return rows

def cache_plan(packs, now, *, budget=MAX_CACHE):
    """Return retained reviewed public pack IDs, newest first; no disk writes or private data."""
    if type(budget) is not int or not 0<=budget<=MAX_CACHE: raise ValueError('invalid cache budget')
    if not isinstance(packs,list) or len(packs)>MAX_RECORDS: raise ValueError('cache inventory')
    candidates=[];seen=set()
    for p in packs:
        if not isinstance(p,dict) or set(p)!={'id','bytes','scope','reviewed_at','expires_at'} or p['scope']!='public_academic': raise ValueError('public cache only')
        key=text(p['id'],100)
        if key in seen or type(p['bytes']) is not int or not 0<p['bytes']<=MAX_CORE: raise ValueError('invalid cache record')
        seen.add(key); review=timestamp(p['reviewed_at']); expires=timestamp(p['expires_at'])
        if review<=now<expires:candidates.append((review,key,p['bytes']))
    selected=[];used=0
    for _,key,size in sorted(candidates,key=lambda r:(r[0],r[1]),reverse=True):
        if used+size<=budget:selected.append(key);used+=size
    return {'retain':selected,'evict':sorted(seen-set(selected)),'bytes':used}
