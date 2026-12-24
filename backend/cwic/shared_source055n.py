"""Bounded public retrieval shared by approved feed consumers. No redirects, cookies or secrets.
Callers independently validate current source permission before using any bytes.
Cache is process-local, short-lived, bounded, and never serves stale data on failure.
"""
from collections import OrderedDict
from threading import RLock
from time import monotonic
from hashlib import sha256
from .source_fetch051 import validate_url,resolve_public,PinnedConnection,MAX_BYTES

class PublicCache:
    def __init__(self,limit=8*1024*1024,ttl=60):
        self.limit=limit;self.ttl=ttl;self.rows=OrderedDict();self.size=0;self.lock=RLock()
    def get(self,key,now):
        with self.lock:
            row=self.rows.get(key)
            if row is None:return None
            if now-row[0]>=self.ttl or now<row[0]:
                self.size-=len(row[1]);del self.rows[key];return None
            self.rows.move_to_end(key);return row[1]
    def discard(self,key):
        with self.lock:
            old=self.rows.pop(key,None)
            if old:self.size-=len(old[1])
    def put(self,key,raw,now):
        if not isinstance(raw,bytes) or len(raw)>self.limit:return
        with self.lock:
            old=self.rows.pop(key,None)
            if old:self.size-=len(old[1])
            while self.rows and (self.size+len(raw)>self.limit or len(self.rows)>=64):
                _,row=self.rows.popitem(last=False);self.size-=len(row[1])
            self.rows[key]=(now,raw);self.size+=len(raw)

CACHE=PublicCache()
TYPES={'json':('application/json',),'feed':('application/rss+xml','application/atom+xml','application/xml','text/xml'),'page':('text/html','application/xhtml+xml'),'csv':('text/csv','application/csv')}
def retrieve(url,hosts,kind,*,fresh=False,scope=None):
    if scope is None:
        return _retrieve(url,hosts,kind,fresh=fresh,scope=scope)
    # Do not apply optional worker limits to unscoped identity-provider requests.
    from .source_admission_r97 import source_admission
    u=validate_url(url,hosts)
    with source_admission(u.hostname,check_budget=False) as check:
        return _retrieve(url,hosts,kind,fresh=fresh,scope=scope,check=check)

def _retrieve(url,hosts,kind,*,fresh=False,scope=None,check=lambda:None):
    if kind not in TYPES:raise ValueError('Unsupported retrieval type')
    u=validate_url(url,hosts)
    # Each call checks the current destination and DNS even on cache hits.
    ip=resolve_public(u.hostname)[0]
    key=(url,kind,ip,tuple(sorted(hosts)))
    if fresh and scope is None:CACHE.discard(key)
    raw=None if fresh or scope is not None else CACHE.get(key,monotonic())
    if raw is not None:return raw
    from .source_cache_rules056 import public_cacheable
    conditional={}; cached=None
    if scope is not None:
        from .source_cache_rules056 import cache_key,validators_match
        from .source_cache056 import load,store,discard,touch
        slot,durable_key=cache_key(scope,url,kind,ip,hosts)
        cached,conditional=load(slot,durable_key)
    check()
    conn=PinnedConnection(u.hostname,ip)
    try:
        if scope is not None:
            from accounts.optional_cost_r98 import require_optional_budget
            require_optional_budget()
        target=(u.path or '/')+('?' + u.query if u.query else '')
        headers={'Accept':', '.join(TYPES[kind]),'User-Agent':'CampusWalkPublicSource/1','Accept-Encoding':'identity',**conditional}
        if scope is not None:
            from .optional_transport_r123 import reserve_exchange
            reserve_exchange(check,target,headers)
        conn.request('GET',target,headers=headers)
        r=conn.getresponse()
        check()
        if r.status==304 and cached is not None and conditional:
            # A fresh origin response validates only this exact scoped representation.
            if not validators_match(r,cached):raise ValueError('Changed validator on 304')
            raw=bytes(cached.body)
            if not public_cacheable(r):discard(slot,durable_key)
            else:touch(cached)
            return raw
        if r.status!=200 or r.getheader('Content-Type','').split(';')[0].strip().lower() not in TYPES[kind] or r.getheader('Content-Encoding','identity').lower()!='identity':raise ValueError('Unsupported source response')
        size=r.getheader('Content-Length')
        if size is not None and not 0<=int(size)<=MAX_BYTES:raise ValueError('Source size exceeds limit')
        from .bounded_read_r97 import bounded_read
        raw=bounded_read(r,MAX_BYTES,check,deadline_seconds=20)
        if size is not None and len(raw)!=int(size):raise ValueError('Incomplete source response')
        if scope is not None:
            if public_cacheable(r):store(slot,durable_key,raw,r.getheader('ETag'),r.getheader('Last-Modified'))
            else:discard(slot,durable_key)
        elif public_cacheable(r):CACHE.put(key,raw,monotonic())
        else:CACHE.discard(key)
        return raw
    finally:conn.close()
