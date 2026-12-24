"""Bounded HTTPS retrieval and deterministic gates. No credentials or arbitrary redirects."""
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
from urllib.robotparser import RobotFileParser
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

class FetchError(ValueError):
    pass

from cwic.optional_transport_r123 import BoundedResponse

class PinnedHTTPS(http.client.HTTPSConnection):
    response_class=BoundedResponse
    def __init__(self, host, ip, timeout):
        super().__init__(host, timeout=timeout, context=ssl.create_default_context())
        self.ip = ip
    def connect(self):
        sock = socket.create_connection((self.ip, 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close(); raise


def public_ips(host):
    ips = {r[4][0] for r in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    if not ips or any(not ipaddress.ip_address(i).is_global for i in ips):
        raise FetchError('Non-public destination')
    return sorted(ips)


def checked(url, hosts):
    p = urlsplit(url)
    if (p.scheme != 'https' or p.hostname not in hosts or p.username or p.password
            or p.port is not None or p.fragment or any(ord(c)<33 or ord(c)==127 for c in url)
            or '\\' in url or len(url)>1200):
        raise FetchError('Unapproved HTTPS URL')
    return p


class Transport:
    def __init__(self, hosts, budget=60, timeout=10, delay=.3, max_bytes=6_000_000):
        self.hosts=set(hosts); self.budget=budget; self.timeout=timeout; self.delay=delay
        self.max_bytes=max_bytes; self.requests=0; self.last={}; self.robots={}; self.public_cache=None
    def get(self, url, limit=None):
        from cwic.source_admission_r97 import source_admission,SourceBusy
        p=checked(url,self.hosts)
        try:
            with source_admission(p.hostname,check_budget=False) as check:
                return self._get(url,p,limit,check)
        except SourceBusy as exc:raise FetchError('Shared source capacity unavailable; retry later') from exc
        except ValueError as exc:
            if isinstance(exc,FetchError):raise
            raise FetchError(str(exc)) from exc
    def _get(self,url,p,limit,check):
        cap=min(limit or self.max_bytes,self.max_bytes)
        if p.hostname=='himalayas.app':self.delay=max(self.delay,1.1)
        for attempt in range(3):
            if self.requests>=self.budget: raise FetchError('Request budget exhausted')
            time.sleep(max(0,self.delay-(time.monotonic()-self.last.get(p.hostname,0))))
            self.requests+=1; self.last[p.hostname]=time.monotonic()
            conn=None; retry=0
            try:
                check()
                ips=public_ips(p.hostname)
                ip=ips[attempt%len(ips)]
                conn=PinnedHTTPS(p.hostname,ip,self.timeout)
                headers={'User-Agent':'CampusWalkJobDiscovery/036','Accept':'application/json, application/xml, text/html','Accept-Encoding':'identity'}
                if p.hostname=='himalayas.app' and (p.path=='/jobs/api' or p.path.startswith('/jobs/api/')):
                    from .credentials044 import provider_key
                    key=provider_key('HIMALAYAS_API_KEY')
                    if key and re.fullmatch(r'hml_[A-Za-z0-9_-]{20,200}',key):
                        from accounts.provider_credit_r94 import reserve, CreditDenied
                        try: reserve('himalayas')
                        except CreditDenied as exc: raise FetchError(str(exc)) from exc
                        headers['Authorization']='Bearer '+key
                cached=None;conditional={};cache_location=None
                # Only exact, explicitly public employer feeds opt in. Never cache credentials,
                # robots, links, cursor requests, or provider-specific authenticated APIs.
                if self.public_cache and url==self.public_cache[0] and not p.query and 'Authorization' not in headers:
                    from cwic.source_cache_rules056 import cache_key,public_cacheable,validators_match
                    from cwic.source_cache056 import load,store,discard,touch
                    from cwic.source_fetch051 import MAX_BYTES
                    cache_location=cache_key(self.public_cache[1],url,'recruitment-feed:'+self.public_cache[2],ip,self.hosts)
                    cached,conditional=load(*cache_location)
                    if cached is not None and len(bytes(cached.body))>min(cap,MAX_BYTES):cached=None;conditional={}
                    headers.update(conditional)
                check()
                from accounts.optional_cost_r98 import require_optional_budget
                if "Authorization" not in headers:require_optional_budget()
                from cwic.optional_transport_r123 import reserve_exchange
                target=(p.path or '/')+('?' + p.query if p.query else '')
                reserve_exchange(check,target,headers)
                conn.request('GET',target,headers=headers)
                res=conn.getresponse()
                check()
                if res.status==304 and cache_location and cached is not None and conditional:
                    if not validators_match(res,cached):raise FetchError('Changed validator on 304')
                    data=bytes(cached.body)
                    if public_cacheable(res):touch(cached)
                    else:discard(*cache_location)
                    return data
                if res.status in (429,500,502,503,504):
                    raw=res.getheader('Retry-After',''); retry=int(raw) if raw.isdigit() else 2**attempt
                    if retry>30: raise FetchError('Provider deferred; retry next scheduled run')
                elif res.status!=200: raise FetchError('HTTP '+str(res.status))
                else:
                    from cwic.bounded_read_r97 import bounded_read
                    data=bounded_read(res,cap,check,deadline_seconds=30)
                    if len(data)>cap: raise FetchError('Response exceeds safety size limit')
                    if cache_location:
                        # Keep existing transport behaviour on unsupported content; simply don't cache it.
                        content_type=res.getheader('Content-Type','').split(';')[0].strip().lower()
                        allowed={'json':{'application/json'},'json_cursor':{'application/json'},'xml':{'application/xml','text/xml'},'rss':{'application/rss+xml','application/xml','text/xml'},'atom':{'application/atom+xml','application/xml','text/xml'},'csv':{'text/csv','application/csv'},'jsonl':{'application/jsonl','application/x-ndjson','application/ndjson'}}
                        size=res.getheader('Content-Length')
                        complete=size is None or (size.isdigit() and int(size)==len(data))
                        if public_cacheable(res) and complete and res.getheader('Content-Encoding','identity').lower()=='identity' and content_type in allowed.get(self.public_cache[2],set()) and 0<len(data)<=MAX_BYTES:
                            store(*cache_location,data,res.getheader('ETag'),res.getheader('Last-Modified'))
                        else:discard(*cache_location)
                    return data
            except (OSError,http.client.HTTPException) as exc:
                if attempt==2: raise FetchError(type(exc).__name__) from exc
                retry=2**attempt
            finally:
                if conn: conn.close()
            if attempt<2: time.sleep(retry)
        raise FetchError('Transient provider failure')
    def json(self,url): return json.loads(self.get(url))
    def public_page(self,url,limit=2_000_000):
        p=checked(url,self.hosts)
        if p.hostname not in self.robots:
            parser=RobotFileParser()
            try: raw=self.get('https://'+p.hostname+'/robots.txt',limit=200_000)
            except FetchError as exc:
                if str(exc)!='HTTP 404':
                    # A missing robots resource is not an individual vacancy closure.
                    if str(exc)=='HTTP 410':raise FetchError('Robots resource unavailable') from exc
                    raise
                raw=b''
            parser.parse(raw.decode('utf-8','replace').splitlines() or ['User-agent: *','Disallow:'])
            self.robots[p.hostname]=parser
        parser=self.robots[p.hostname]
        if not parser.can_fetch('CampusWalkJobDiscovery',url):raise FetchError('robots policy prohibits retrieval')
        delay=parser.crawl_delay('CampusWalkJobDiscovery')
        if delay and delay>30:raise FetchError('Provider crawl delay exceeds worker budget')
        if delay:self.delay=max(self.delay,delay)
        return self.get(url,limit)


def canonical(url):
    p=urlsplit(url)
    return urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path.rstrip('/'),urlencode(sorted((k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if not k.lower().startswith('utm_') and k.lower() not in {'ref','source'})),''))


def fingerprint(employer,title,location):
    norm=lambda x: re.sub(r'[^\w]+',' ',str(x).casefold()).strip()
    return hashlib.sha256('|'.join(map(norm,(employer,title,location))).encode()).hexdigest()

# Pay is evidence, not an assumption derived from employment type.
UNPAID=re.compile(r'\b(?:unpaid|volunteer(?: only| position| role)?|commission[- ]only|no compensation|without pay|non[- ]paid)\b',re.I)
PAID=re.compile(r'\b(?:paid (?:internship|role|position|project|training|opportunity|per (?:hour|task|word|approved asset|assignment))|competitive salary|salary range|annual salary|monthly salary|hourly (?:pay|rate)|compensated internship|remuneration|stipend)\b|(?:₦|\$|€|£|\bUSD\s*|\bNGN\s*|\bGBP\s*|\bEUR\s*)\s*\d[\d,.]*',re.I)
GENERIC=re.compile(r'\b(?:talent pool|talent community|join our network|expression of interest|general application|future opportunities|register your interest|open application|trainers network|talent network|candidate pool|general registration|general inbound|join the (?:outlier )?expert community|submit your interest)\b',re.I)
CLOSED=re.compile(r'\b(?:this (?:job|position|vacancy|posting) (?:is (?:no longer available|closed|expired)|has been filled)|no longer accepting applications|applications (?:are now|have) closed)\b',re.I)
RESTRICTED=re.compile(r'\b(?:must (?:reside|live|be based|be located)|work authori[sz]ation required|security clearance required|citizenship required|visa sponsorship (?:is not|not) available|only (?:applicants|candidates|residents))\b',re.I)

def pay_evidence(title,desc):
    text=title+' '+desc
    if UNPAID.search(text): return 'unpaid',''
    if re.search(r'\b(?:not paid|no salary|no stipend|no remuneration|uncompensated|self[- ]funded)\b',text,re.I):return 'unpaid',''
    if re.search(r'\b(?:salary|pay|compensation|stipend|remuneration) (?:is |will be )?(?:not disclosed|unconfirmed|unknown|to be determined)\b',text,re.I):return 'unconfirmed',''
    m=PAID.search(text)
    if m and re.match(r'(?:₦|\$|€|£|USD|NGN|GBP|EUR)',m.group(0),re.I) and not re.search(r'\b(?:salary|pay|compensation|stipend|remuneration|hourly rate|earnings)\b',text,re.I):m=None
    return ('paid',m.group(0)) if m else ('unconfirmed','')

def is_generic(title): return bool(GENERIC.search(title))

def link_open(data):
    # A 200 response is insufficient to establish eligibility; this is only a closure check.
    return not CLOSED.search(data.decode('utf-8','replace'))
