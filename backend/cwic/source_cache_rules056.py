"""Pure, bounded cache identity and conditional response checks. Public sources only."""
import hashlib,json,re
from datetime import timedelta
from .source_fetch051 import MAX_BYTES
SLOTS=32
MAX_AGE=timedelta(hours=24)

def scope_key(domain,identity,permission):
    if domain not in {'opportunities','institution','registry','worklife','recruitment','knowledge'}:raise ValueError('Unknown public source domain')
    if not isinstance(identity,str) or not identity or len(identity)>2048:raise ValueError('Invalid source identity')
    return hashlib.sha256(json.dumps([domain,identity,permission],sort_keys=True,separators=(',',':')).encode()).hexdigest()

def cache_key(scope,url,kind,ip,hosts):
    if not isinstance(scope,str) or not re.fullmatch(r'[0-9a-f]{64}',scope):raise ValueError('Invalid permission scope')
    key=hashlib.sha256(json.dumps([scope,url,kind,ip,sorted(hosts)],separators=(',',':')).encode()).hexdigest()
    return int(key[:8],16)%SLOTS,key

def validator(value):
    return value if isinstance(value,str) and 0<len(value)<=512 and all(32<=ord(c)<127 for c in value) else ''

def conditional_headers(row,key,now):
    if not row or row.key!=key or not now-MAX_AGE<=row.checked_at<=now:return {}
    body=bytes(row.body)
    if not 0<len(body)<=MAX_BYTES or hashlib.sha256(body).hexdigest()!=row.digest:return {}
    headers={}
    if validator(row.etag):headers['If-None-Match']=row.etag
    if validator(row.last_modified):headers['If-Modified-Since']=row.last_modified
    return headers


def public_cacheable(response):
    return not any(x in response.getheader('Cache-Control','').lower() for x in ('no-store','private','no-cache','must-revalidate','max-age=0')) and not response.getheader('Set-Cookie') and response.getheader('Vary','').strip() in ('','Accept','Accept-Encoding')

def validators_match(response,row):
    return not ((response.getheader('ETag') and response.getheader('ETag')!=row.etag) or (response.getheader('Last-Modified') and response.getheader('Last-Modified')!=row.last_modified))
