"""Automatic source policy discovery with bounded public probes and durable expiry.
Reuse the existing public declaration snapshot table under disjoint keys. No owner grants are written.
"""
import json
import secrets
from datetime import timedelta
from urllib.parse import urlsplit
from django.db.models import Q
from django.utils import timezone
from accounts.worker_run056y import checkpoint, WorkerStop
from .models import CareerPublisherDirectory056
from .autonomous_source_rules056 import grants
from .opportunity_policy_rules_r82 import direct_manifest, exact_page_license, page_policy, policy_key
from .publisher_directory_rules056 import MANIFEST_PATH,host_name
from .shared_source055n import retrieve
from .source_cache_rules056 import scope_key

TTL=timedelta(days=3)
NEGATIVE_TTL=timedelta(days=7)

def available(now):
    result=[]
    # Separate cached probes from configured trusted directory rows by a checked key namespace.
    for row in CareerPublisherDirectory056.objects.filter(valid_until__gt=now,checked_at__lte=now,publisher_count__gt=0).iterator(chunk_size=100):
        try:
            if row.key==policy_key(row.url,'manifest') and row.url=='https://'+host_name(urlsplit(row.url).hostname)+MANIFEST_PATH:
                if not isinstance(row.declarations,list) or len(row.declarations)>4:continue
                for d in row.declarations:
                    for p in grants(json.dumps([d]),now):
                        if p['domain']=='opportunities' and p['host']==urlsplit(row.url).hostname and p['permission_url']==row.url:
                            result.append(dict(p,expiry=min(p['expiry'],row.valid_until)))
            elif row.key==policy_key(row.url,'page') and isinstance(row.declarations,list) and len(row.declarations)==1:
                d=row.declarations[0]
                if isinstance(d,dict) and set(d)=={'license_url'}:result.append(page_policy(row.url,d['license_url'],row.valid_until))
        except (ValueError,TypeError,KeyError,AttributeError):continue
    return result

def _probe(url,mode,now):
    from .autonomous_opportunities056 import robots_allows
    host=host_name(urlsplit(url).hostname);key=policy_key(url,mode)
    row,_=CareerPublisherDirectory056.objects.get_or_create(key=key,defaults={'url':url})
    if row.url!=url:raise ValueError('Policy cache identity mismatch')
    if row.valid_until and row.valid_until>now:return
    token=secrets.token_hex(16)
    if not CareerPublisherDirectory056.objects.filter(key=key).filter(Q(lease_until__isnull=True)|Q(lease_until__lte=now)).filter(Q(valid_until__isnull=True)|Q(valid_until__lte=now)).update(probe_token=token,lease_until=now+timedelta(minutes=10),attempted_at=now):return
    declarations=[];error='';duration=NEGATIVE_TTL
    try:
        checkpoint()
        if not robots_allows(url):raise ValueError('Access policy denied')
        raw=retrieve(url,{host},'json' if mode=='manifest' else 'page',fresh=True,scope=scope_key('opportunities',url,['policy-probe',mode]))
        checkpoint()
        if mode=='manifest':declarations=direct_manifest(raw,host,timezone.now())
        else:
            license_url=exact_page_license(raw)
            if license_url:declarations=[{'license_url':license_url}]
        if declarations:duration=TTL
        else:error='No explicit applicable published policy'
    except WorkerStop:
        CareerPublisherDirectory056.objects.filter(key=key,probe_token=token).update(probe_token='',lease_until=None)
        raise
    except Exception as exc:
        error=type(exc).__name__;duration=timedelta(hours=12)
    end=timezone.now()
    try:checkpoint()
    except WorkerStop:
        CareerPublisherDirectory056.objects.filter(key=key,probe_token=token).update(probe_token='',lease_until=None)
        raise
    CareerPublisherDirectory056.objects.filter(key=key,probe_token=token,lease_until__gt=end).update(declarations=declarations,checked_at=end,valid_until=end+duration,publisher_count=int(bool(declarations)),rejected_count=int(not declarations),last_error=error,probe_token='',lease_until=None)

def resolve(source,now):
    from .autonomous_opportunities056 import policy_for
    host=host_name(urlsplit(source.feed_url).hostname)
    # Manifest probe once per host, including failed probes. A page can also carry its own exact licence.
    _probe('https://'+host+MANIFEST_PATH,'manifest',now)
    p=policy_for(source.feed_url)
    if p:return p
    if source.feed_format=='hub':_probe(source.feed_url,'page',now)
    return policy_for(source.feed_url)

def assert_current_document(raw,policy):
    if policy and policy.get('exact_url_r82') and exact_page_license(raw)!=policy['license_url_r82']:
        # Immediate revocation of the cached exact-page policy. No other source is affected.
        CareerPublisherDirectory056.objects.filter(key=policy_key(policy['exact_url_r82'],'page')).update(valid_until=timezone.now(),declarations=[],last_error='Document license changed')
        raise ValueError('Document license changed')
