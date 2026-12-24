"""Shared publisher grants. A public URL or robots allowance is not a distribution grant.
A verified publisher policy authorizes a bounded class of endpoints, not individual listings.
No network access, secrets, or permission inferred from arbitrary HTML.
"""
import hashlib,json,re
from datetime import datetime,timedelta
from urllib.parse import urlsplit,unquote,parse_qsl
from .source_fetch051 import validate_url

FORMATS={'opportunities':{'hub','feed','json'},'recruitment':{'json','rss','xml','atom','csv','jsonl'}}

def grants(raw,now):
    if not raw:return []
    if len(raw)>100000:raise ValueError('Policy configuration too large')
    records=json.loads(raw)
    if not isinstance(records,list) or len(records)>100:raise ValueError('Invalid publisher grants')
    out=[];seen=set()
    for row in records:
        if not isinstance(row,dict) or set(row)!={'domain','publisher','host','path_prefix','permission_url','basis','expires_at','seeds'}:raise ValueError('Invalid publisher grant fields')
        domain,host,prefix=row['domain'],row['host'],row['path_prefix']
        if not isinstance(domain,str) or domain not in FORMATS or not isinstance(host,str) or not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]{0,250}[a-z0-9])?',host) or '.' not in host:raise ValueError('Invalid publisher host')
        if not isinstance(prefix,str) or not re.fullmatch(r'/(?:[A-Za-z0-9_.~-]+/)*',prefix) or any(p in ('.','..') for p in prefix.split('/')):raise ValueError('Use a literal path directory prefix')
        # Existing recruitment transport authorizes a whole exact host, not path-scoped detail links.
        if domain=='recruitment' and prefix!='/':raise ValueError('Recruitment grant must explicitly cover exact host')
        if not isinstance(row['publisher'],str) or not 3<=len(row['publisher'])<=120 or not isinstance(row['basis'],str) or not 25<=len(row['basis'])<=1000:raise ValueError('Explicit identity and permission evidence required')
        # Permission evidence must be on the same publisher host; no arbitrary third-party claims.
        validate_url(row['permission_url'],{host})
        if not isinstance(row['expires_at'],str):raise ValueError('Invalid expiry')
        expiry=datetime.fromisoformat(row['expires_at'].replace('Z','+00:00'))
        if expiry.tzinfo is None:raise ValueError('Timezone-qualified permission expiry required')
        if expiry<=now:continue
        if expiry>now+timedelta(days=366):raise ValueError('Permission must be re-reviewed within a year')
        seeds=row['seeds']
        if not isinstance(seeds,list) or not 1<=len(seeds)<=20:raise ValueError('Invalid seed list')
        key=(domain,host,prefix)
        if key in seen:raise ValueError('Duplicate publisher scope')
        seen.add(key)
        policy={**row,'expiry':expiry,'digest':hashlib.sha256(json.dumps(row,sort_keys=True,separators=(',',':')).encode()).hexdigest()}
        seen_urls=set()
        for seed in seeds:
            if not isinstance(seed,dict) or set(seed)!={'url','format'} or not isinstance(seed['format'],str) or seed['format'] not in FORMATS[domain] or not in_scope(seed['url'],policy):raise ValueError('Invalid seed endpoint')
            if seed['url'] in seen_urls:raise ValueError('Duplicate publisher seed URL')
            seen_urls.add(seed['url'])
            if domain=='recruitment' and (len(seed['url'])>800 or not urlsplit(seed['url']).path.strip('/')):raise ValueError('Recruitment seed must be an exact feed endpoint')
        out.append(policy)
    # Overlapping grants would make identity/permission provenance ambiguous.
    for i,a in enumerate(out):
        for b in out[i+1:]:
            if a['domain']==b['domain'] and a['host']==b['host'] and (a['path_prefix'].startswith(b['path_prefix']) or b['path_prefix'].startswith(a['path_prefix'])):raise ValueError('Overlapping publisher scopes')
    return out

def in_scope(url,policy):
    try:
        if len(url)>1000:return False
        u=validate_url(url,{policy['host']});path=u.path or '/'
        # Reject encoded separators, traversal, and user-specific query parameters from grants.
        if u.query:
            allowed={'id','job_id','opportunity_id','posting_id','slug','p','page','utm_source','utm_medium','utm_campaign','utm_content','utm_term','gclid','fbclid'}
            pairs=parse_qsl(u.query,keep_blank_values=True,max_num_fields=12,strict_parsing=True)
            if not pairs or any(k not in allowed or not re.fullmatch(r'[A-Za-z0-9_.~-]{1,160}',v) for k,v in pairs):return False
            page=[v for k,v in pairs if k=='page']
            if page and (policy['domain']!='opportunities' or len(page)!=1 or not re.fullmatch(r'[1-9]\d?',page[0]) or int(page[0])>50):return False
        if '%' in path or unquote(path)!=path or '//' in path or any(x in ('.','..') for x in path.split('/')):return False
        if policy.get('exact_url_r82'):return url==policy['exact_url_r82']
        return path.startswith(policy['path_prefix']) or path==policy['path_prefix'].rstrip('/')
    except (ValueError,TypeError):return False

def score(*,permission,authentic,robots,quality,relevance,reliable,fresh):
    """Mandatory gates override the illustrative weighted score. No assumed quality from an empty feed."""
    points=25*bool(authentic)+20*bool(permission)+20*bool(quality)+15*bool(relevance)+10*bool(reliable)+10*bool(fresh)
    return points,bool(permission and authentic and robots and quality and relevance and reliable and points>=85)
