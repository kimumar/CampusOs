"""Exact, publicly licensed YubHub feeds. No permission inferred for unrelated ATS boards."""
import hashlib, json, re
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlsplit
from datetime import timedelta
from .safety036 import checked, canonical, Transport, link_open, is_generic

PROVIDER='yubhub040'
CREDIT='Data by YubHub (https://yubhub.co)'
TERMS='https://yubhub.co/api/'
LICENSE='https://creativecommons.org/licenses/by/4.0/'
HOST='feeds.yubhub.co'
DIRECTORY='https://yubhub.co/free-job-feeds/'
DIRECTORY_TASK='gigs041_licensed_directory'
FEED_PATH=re.compile(r'/facet/(graduate|internship)/([a-z0-9][a-z0-9-]{0,79})\.(?:json|rss|xml)')
# Published facet names from YubHub's public feed directory; JSON format documented.
FACETS={
 'graduate':('engineering','sales','finance','operations','marketing','customer-service','it','education','data-science','research','design','human-resources','consulting'),
 'internship':('sales','human-resources','data-science','research','it','consulting','communications','design','education','customer-service','language-services','game-development','policy-public-affairs'),
}
URLS={f'https://{HOST}/facet/{kind}/{slug}.json':f'YubHub {kind}: {slug}' for kind,slugs in FACETS.items() for slug in slugs}
# Only known public ATS and project-page routes. No arbitrary URLs from feed fetched.
ATS={
 'boards.greenhouse.io':r'/[A-Za-z0-9_-]+/jobs/\d+/?',
 'job-boards.greenhouse.io':r'/[A-Za-z0-9_-]+/jobs/\d+/?',
 'jobs.lever.co':r'/[A-Za-z0-9_-]+/[a-fA-F0-9-]{36}/?',
 'jobs.ashbyhq.com':r'/[A-Za-z0-9_-]+/[a-fA-F0-9-]{36}/?',
 'jobs.smartrecruiters.com':r'/[A-Za-z0-9_-]+/\d+(?:-[^/]+)?/?',
 'apply.workable.com':r'/[A-Za-z0-9_-]+/j/[A-Za-z0-9]+/?',
 'jobs.workable.com':r'/view/[A-Za-z0-9]+/[^/]+/?',
 'jobs.micro1.ai':r'/post/[a-fA-F0-9-]{36}/?',
 'www.oneforma.com':r'/projects/[A-Za-z0-9_-]+/?',
 'app.outlier.ai':r'/opportunities/[0-9]{5,20}/?',
 'www.utest.com':r'/projects/[A-Za-z0-9_-]+/?',
}
class PermissionMissing(ValueError):pass

def feed_name(url):
    try:
        parsed=checked(url,{HOST})
        match=FEED_PATH.fullmatch(parsed.path)
        if not match or parsed.query or parsed.fragment or not parsed.path.endswith('.json'):return None
        return 'YubHub '+match[1]+': '+match[2]
    except (ValueError,TypeError,AttributeError):return None

class DirectoryLinks(HTMLParser):
    def __init__(self):super().__init__();self.links=set();self.words=[]
    def handle_starttag(self,tag,attrs):
        if tag!='a':return
        url=dict(attrs).get('href','')
        try:
            parsed=checked(url,{HOST});match=FEED_PATH.fullmatch(parsed.path)
            if match and not parsed.query and not parsed.fragment:
                self.links.add('https://'+HOST+'/facet/'+match[1]+'/'+match[2]+'.json')
        except (ValueError,TypeError,AttributeError):pass
    def handle_data(self,data):self.words.append(data)

def directory_urls(data):
    parser=DirectoryLinks();parser.feed(data.decode('utf-8','replace'))
    words=' '.join(' '.join(parser.words).casefold().split())
    if 'free to redistribute' not in words or 'attribution' not in words or 'yubhub' not in words:
        raise PermissionMissing('Directory redistribution notice missing')
    return {url:feed_name(url) for url in sorted(parser.links)[:500]}

def discover_directory():
    from django.utils import timezone
    from .models import MaintenanceRun
    now=timezone.now()
    last=MaintenanceRun.objects.filter(task=DIRECTORY_TASK,finished_at__isnull=False).order_by('-pk').first()
    if last and last.finished_at>now-timedelta(hours=24 if last.status=='success' else 2):return {'directory_not_due':1}
    event=MaintenanceRun.objects.create(task=DIRECTORY_TASK)
    try:
        found=directory_urls(Transport({'yubhub.co'},budget=4,delay=2.1).public_page(DIRECTORY))
        if not found:raise ValueError('No documented early-career links found')
        from .models import JobSource,SourceEvidence037
        created=0
        for url,name in found.items():
            # Never modify an existing source or bypass an Owner disable decision.
            if JobSource.objects.filter(base_url=url,access_method=PROVIDER).exists():continue
            source,new=JobSource.objects.get_or_create(name=name,defaults={'base_url':url,'access_method':PROVIDER})
            if new:SourceEvidence037.objects.get_or_create(source=source);created+=1
        event.status='success';event.details={'directory_endpoints':len(found),'directory_registered':created}
    except Exception as exc:
        event.status='failed';event.details={'directory_error':type(exc).__name__}
    finally:event.finished_at=timezone.now();event.save()
    return event.details

def rotate_rows(rows,cursor):
    ordered=sorted(rows,key=lambda row:row['source_id'])
    if not cursor:return ordered
    return [r for r in ordered if r['source_id']>cursor]+[r for r in ordered if r['source_id']<=cursor]

# Same worker can reuse the approval probe; never double-poll a feed within an hour.
_APPROVAL_CACHE={}

def direct_url(url):
    try:
        p=checked(url,set(ATS))
        if not re.fullmatch(ATS[p.hostname],p.path):return None
        # Never pass arbitrary redirect query parameters from a syndicated feed.
        return 'https://'+p.hostname+p.path.rstrip('/')
    except (ValueError,TypeError,AttributeError):return None

def parse_feed(raw):
    obj=json.loads(raw)
    if not isinstance(obj,dict) or not isinstance(obj.get('jobs'),list):raise ValueError('Unexpected licensed feed schema')
    rights=str(obj.get('x-rights',''))
    if 'free to redistribute with attribution' not in rights.casefold() or CREDIT.casefold() not in rights.casefold():raise PermissionMissing('Explicit feed attribution notice missing')
    if len(obj['jobs'])>100:raise ValueError('Unexpected feed limit')
    return obj['jobs']

def _txt(s):
    return re.sub(r'\s+',' ',unescape(re.sub(r'<[^>]+>',' ',str(s or '')))).strip()

def _names(record):
    geo=record.get('applicantLocationRequirements') or []
    if isinstance(geo,dict):geo=[geo]
    return [str(x.get('name','')).strip() for x in geo if isinstance(x,dict) and x.get('name')] if isinstance(geo,list) else []

def normalize_record(record):
    """Normalize original employer JobPosting; no AI-derived eligibility fields used."""
    if not isinstance(record,dict):return None
    title=record.get('title');desc=record.get('description');org=record.get('hiringOrganization')
    if not isinstance(title,str) or not isinstance(desc,str) or not isinstance(org,dict) or not isinstance(org.get('name'),str):return None
    if not title.strip() or not org['name'].strip() or is_generic(title):return None
    url=direct_url(record.get('x-apply-url') or record.get('url'))
    if not url:return None
    desc=_txt(desc)[:10000];remote=str(record.get('jobLocationType','')).upper()=='TELECOMMUTE'
    if not remote:
        places=record.get('jobLocation') or []
        if isinstance(places,dict):places=[places]
        remote=any(isinstance(x,dict) and (str(x.get('name','')).strip().casefold() in ('remote','fully remote') or isinstance(x.get('address'),dict) and str(x['address'].get('addressLocality','')).strip().casefold() in ('remote','fully remote')) for x in places) if isinstance(places,list) else False
    names=_names(record);allowed=[x for x in names if x.casefold() in {'nigeria','ng','africa','west africa','worldwide','global'}]
    excluded=bool(names and not allowed)
    loc='Remote' if remote else '';work='remote' if remote else ''
    if remote and allowed:loc+=' - '+('Nigeria' if any(x.casefold() in {'ng','nigeria'} for x in allowed) else allowed[0])
    elif remote and names:loc+=' - '+names[0]
    if not remote:
        places=record.get('jobLocation') or []
        if isinstance(places,dict):places=[places]
        for place in places if isinstance(places,list) else []:
            addr=place.get('address',{}) if isinstance(place,dict) else {}
            if not isinstance(addr,dict):continue
            country=addr.get('addressCountry');country=country.get('name') if isinstance(country,dict) else country
            if str(country).casefold() in ('ng','nigeria'):
                loc=', '.join(str(addr.get(k)) for k in ('addressLocality','addressRegion') if addr.get(k))+', Nigeria';work='onsite';break
        # A plain onsite foreign location must never become neutral remote.
        if not loc:return None
    sal=record.get('baseSalary');salary=''
    if isinstance(sal,dict) and isinstance(sal.get('value'),dict):
        val=sal['value'];currency=str(sal.get('currency','')).upper()
        nums=[val[k] for k in ('value','minValue','maxValue') if isinstance(val.get(k),(int,float)) and not isinstance(val[k],bool) and 0<val[k]<1e9]
        if nums and currency in {'NGN','USD','GBP','EUR'}:salary=' Salary: '+currency+' '+str(nums[0])
    exp=record.get('experienceRequirements')
    if isinstance(exp,dict) and 'monthsOfExperience' in exp:
        try:
            if int(exp['monthsOfExperience'])>24:return None
        except (TypeError,ValueError):return None
    return {'source_id':hashlib.sha256(canonical(url).encode()).hexdigest(),'title':title.strip()[:240],'employer':org['name'].strip()[:200],'application_url':url,'location':loc[:160],'workplace_type':work,'_screening_description':desc+salary,'_geography_excluded':excluded,'deadline':str(record.get('validThrough') or '')}

def config(source):
    if feed_name(source.base_url)!=source.name:raise ValueError('Unlisted licensed feed')
    return {'provider':PROVIDER,'host':HOST,'url':source.base_url,'name':source.name,'employer':source.name}

def read_feed(url,transport):
    if not feed_name(url):raise ValueError('Unlisted licensed feed')
    return parse_feed(transport.get(url))

def collect(cfg, transport):
    rows=_APPROVAL_CACHE.pop(cfg['url'],None)
    if rows is None:rows=read_feed(cfg['url'],transport)
    # Feed metadata is merely a prefilter. Actual employer evidence is checked before publication.
    candidates=[]
    for r in rows:
        if not isinstance(r,dict):continue
        if r.get('x-experience-level') in ('senior','executive','mid','staff'):continue
        n=normalize_record(r)
        if n and not n.get('_geography_excluded'):candidates.append(n)
        elif n:continue
        # Some feeds omit schema.org location type but have provider-derived fields.
        # Retain such leads only for primary-page verification (not evidence for publication).
        elif (url:=direct_url(r.get('x-apply-url') or r.get('url'))) and isinstance(r.get('title'),str) and not is_generic(r['title']) and isinstance(r.get('hiringOrganization'),dict):
            if r.get('x-work-arrangement')=='remote' or 'nigeria' in str(r.get('jobLocation','')).casefold():
                candidates.append({'source_id':hashlib.sha256(canonical(url).encode()).hexdigest(),'title':r['title'][:240],'employer':str(r['hiringOrganization'].get('name',''))[:200],'application_url':url,'location':'','workplace_type':'','_screening_description':'','deadline':''})
    return {'candidates':candidates,'errors':[],'partial':False,'raw_count':len(rows)}

def primary_record(row, data):
    from .structured035 import Page,walk
    if not link_open(data):return None
    p=Page();p.feed(data.decode('utf-8','replace'))
    def norm(s):return re.sub(r'[^\w]+',' ',s.casefold()).strip()
    matches=[]
    for obj in walk(p.objects):
        if not isinstance(obj.get('title'),str) or norm(obj['title'])!=norm(row['title']):continue
        org=obj.get('hiringOrganization')
        if not isinstance(org,dict) or not isinstance(org.get('name'),str) or norm(org['name'])!=norm(row['employer']):continue
        if obj.get('url') and direct_url(obj['url'])!=row['application_url']:continue
        # Source of salary and location is the primary employer page, not the syndicator.
        primary=dict(obj);primary.pop('x-apply-url',None);primary['url']=row['application_url'];n=normalize_record(primary)
        if n:matches.append(n)
    return matches[0] if len(matches)==1 else None

def approve_batch(limit=4):
    """Auto-approve only exact documented licensed feeds after checking live notice.
    Failed probes are isolated, owner-disabled sources never re-enabled.
    """
    from django.db import transaction
    from django.utils import timezone
    from .models import JobSource,SourceEvidence037
    now=timezone.now();counts={'registered':0,'approved':0,'failed':0,'skipped':0}
    for url,name in URLS.items():
        with transaction.atomic():
            s,created=JobSource.objects.get_or_create(name=name,defaults={'base_url':url,'access_method':PROVIDER})
            if s.base_url!=url or s.access_method!=PROVIDER:continue
            ev,_=SourceEvidence037.objects.get_or_create(source=s)
            counts['registered']+=int(created)
    due=SourceEvidence037.objects.filter(source__access_method=PROVIDER,status__in=['discovered','review_required','degraded']).exclude(source__enabled=True).order_by('last_probe','pk')
    for ev in due.select_related('source'):
        if counts['approved']+counts['failed']>=limit:break
        if ev.status=='review_required' and ev.details.get('owner_disabled'):continue
        if ev.last_probe and ev.last_probe>now-timedelta(hours=6):continue
        s=ev.source
        if feed_name(s.base_url)!=s.name:continue
        try:
            rows=read_feed(s.base_url,Transport({HOST},budget=3,delay=2.1))
            with transaction.atomic():
                locked=JobSource.objects.select_for_update().get(pk=s.pk); current=SourceEvidence037.objects.select_for_update().get(pk=ev.pk)
                if locked.base_url!=s.base_url or current.status=='disabled':continue
                locked.enabled=True;locked.distribution_permitted=True;locked.terms_checked_at=now;locked.save(update_fields=['enabled','distribution_permitted','terms_checked_at'])
                current.status='connected';current.permission_url=TERMS;current.permission_note=CREDIT+'; CC BY 4.0; verified live feed redistribution notice; direct employer links only; '+LICENSE;current.permission_expires=now+timedelta(days=30);current.raw_count=len(rows);current.last_probe=now;current.last_error='';current.details={'permission_basis':'documented licence and live notice'};current.save()
            _APPROVAL_CACHE[s.base_url]=rows
            counts['approved']+=1
        except Exception as exc:
            ev.status='degraded';ev.last_probe=now;ev.last_error=type(exc).__name__;ev.save(update_fields=['status','last_probe','last_error']);counts['failed']+=1
    return counts
