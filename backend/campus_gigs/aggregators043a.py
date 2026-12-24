"""Public, unauthenticated partner APIs. Never scrape or rewrite Apply URLs."""
import hashlib, math, re
from datetime import datetime, timezone, timedelta
from urllib.parse import urlencode
from html.parser import HTMLParser
from .safety036 import checked, FetchError

PROVIDERS={
 'himalayas':{'host':'himalayas.app','name':'Himalayas','url':'https://himalayas.app/jobs/api/search','interval':2},
 'jobicy':{'host':'jobicy.com','name':'Jobicy','url':'https://jobicy.com/api/jobs','interval':3},
}
class Text(HTMLParser):
 def __init__(self):super().__init__(convert_charrefs=True);self.parts=[]
 def handle_data(self,data):self.parts.append(data)
def text(value):
 if not isinstance(value,str):return ''
 p=Text();p.feed(value[:100000]);return ' '.join(p.parts)[:16000]
def valid_link(provider,url):
 try:
  path=checked(url,{PROVIDERS[provider]['host']}).path
  pattern=r'/companies/[A-Za-z0-9_-]+/jobs/[A-Za-z0-9_-]+/?' if provider=='himalayas' else r'/jobs/[A-Za-z0-9_-]+/?'
  return bool(re.fullmatch(pattern,path)) and path.rstrip('/').rsplit('/',1)[-1].lower() not in ('apply','search','register','signup','careers','jobs')
 except (ValueError,TypeError,AttributeError,KeyError):return False

def config(source):
 p=PROVIDERS[source.access_method]
 if source.base_url!=p['url']:raise ValueError('Noncanonical aggregator endpoint')
 return {'provider':source.access_method,**p}

def normalize(provider,raw):
 if not isinstance(raw,dict):return None
 h=provider=='himalayas'; url=raw.get('applicationLink' if h else 'url')
 title=raw.get('title' if h else 'jobTitle'); employer=raw.get('companyName')
 if not valid_link(provider,url) or not all(isinstance(x,str) and x.strip() for x in (title,employer)):return None
 if h:
  guid=raw.get('guid'); countries=raw.get('locationRestrictions'); zones=raw.get('timezoneRestrictions')
  if not isinstance(guid,str) or not guid or not isinstance(countries,list) or not all(isinstance(c,str) for c in countries) or not isinstance(zones,list):return None
  if zones and (not all(type(z) in (int,float) for z in zones) or 1 not in zones):return None
  if countries and not any(c.strip().casefold() in ('ng','nga','nigeria') for c in countries):return None
  location='Remote - Nigeria' if countries else 'Remote - Worldwide'
  jid=hashlib.sha256(guid.encode()).hexdigest(); deadline=raw.get('expiryDate')
  if type(deadline) not in (int,float):return None
  try: deadline=datetime.fromtimestamp(deadline,timezone.utc).isoformat()
  except (ValueError,OverflowError,OSError):return None
  level=raw.get('seniority');desc=text(raw.get('description'))
 else:
  jid=raw.get('id');geo=raw.get('jobGeo');deadline=''
  if type(jid) is not int or jid<=0 or not isinstance(geo,str):return None
  # Explicit, narrow geographical acceptance. Ambiguous regions are not Nigeria evidence.
  geo=geo.strip().casefold()
  if geo in ('anywhere','worldwide','global'):location='Remote - Worldwide'
  elif geo in ('nigeria','africa','west africa'):location='Remote - '+geo.title()
  else:return None
  jid=str(jid);level=raw.get('jobLevel');desc=text(raw.get('jobDescription'))
 # Seniority labels add evidence, never override contradictory requirements in the description.
 levels=level if isinstance(level,list) else [level]
 if any(isinstance(v,str) and re.search(r'\b(senior|lead|principal|executive|director|mid|manager)\b',v,re.I) for v in levels):return None
 beginner=any(isinstance(v,str) and v.strip().lower() in ('junior','entry level','entry-level','internship','intern','graduate') for v in levels)
 cur=raw.get('currency' if h else 'salaryCurrency'); amount=raw.get('minSalary' if h else 'salaryMin') or raw.get('maxSalary' if h else 'salaryMax')
 period=raw.get('salaryPeriod')
 if cur in ('USD','GBP','EUR','NGN') and type(amount) in (int,float) and math.isfinite(amount) and 0<amount<1e9 :
  desc+=f' Salary: {cur} {amount:g}'+(' '+period if period in ('hourly','weekly','fortnightly','monthly','annual','yearly','daily') else '')+'.'
 return {'source_id':jid,'title':title[:240],'employer':employer[:200],'application_url':url,'location':location,'workplace_type':'remote','_screening_description':desc,'deadline':deadline,'_beginner_label':beginner}

def fetch_page(cfg,t,checkpoint=None):
 p=cfg['provider']; cp=checkpoint or {}; params={'country':'NG','page':max(1,min(10000,int(cp.get('page',1))))} if p=='himalayas' else {'count':100}
 if p=='himalayas' and cp.get('targeted'):
  params.update(seniority='Entry-level',sort='recent')
 if p=='jobicy' and isinstance(cp.get('cursor'),str) and cp['cursor']:params['cursor']=cp['cursor']
 try: data=t.json(cfg['url']+'?'+urlencode(params))
 except FetchError as e:
  if p=='jobicy' and 'cursor' in params and str(e)=='HTTP 400':
   params.pop('cursor');data=t.json(cfg['url']+'?'+urlencode(params))
  else:raise
 if not isinstance(data,dict) or data.get('success') is False or not isinstance(data.get('jobs'),list) or len(data['jobs'])>(20 if p=='himalayas' else 100):raise FetchError('Invalid aggregator feed')
 rows=[r for raw in data['jobs'] if (r:=normalize(p,raw)) is not None]
 if p=='himalayas':
  page=params['page'];next_cp={'page':page+1} if data['jobs'] and page<10000 else {'page':1}
  if 'targeted' in cp:next_cp['targeted']=bool(cp['targeted'])
 else:
  token=data.get('nextCursor');next_cp={'cursor':token} if isinstance(token,str) and 0<len(token)<=700 and token!=params.get('cursor') else {}
 return {'candidates':rows,'raw_count':len(data['jobs']),'errors':[],'aggregator_checkpoint':next_cp}

def status_jobicy(t,ids):
 ids=list(dict.fromkeys(str(i) for i in ids if re.fullmatch(r'[1-9]\d{0,18}',str(i))))[:100]
 if not ids:return {}
 data=t.json(PROVIDERS['jobicy']['url']+'/status?'+urlencode({'ids':','.join(ids)}))
 if not isinstance(data,dict) or data.get('success') is False or not isinstance(data.get('jobs'),list):raise FetchError('Invalid status response')
 return {str(r['id']):r['status'] for r in data['jobs'] if isinstance(r,dict) and 'id' in r and r.get('status') in ('active','closed','unknown') and str(r['id']) in ids}

def detail_himalayas(t,url):
 if not valid_link('himalayas',url):raise FetchError('Invalid Himalayas listing URL')
 path=checked(url,{'himalayas.app'}).path.rstrip('/')
 data=t.json('https://himalayas.app/jobs/api'+path)
 if not isinstance(data,dict):raise FetchError('Invalid detail response')
 return normalize('himalayas',data.get('job'))

# Approval probe and ingestion share a response only within the current worker process.
PROBE_CACHE={}
def probe(cfg,t):
 result=fetch_page(cfg,t);PROBE_CACHE[cfg['provider']]=result;return result

def seed():
 from .models import JobSource,SourceEvidence037
 for p,c in PROVIDERS.items():
  src,_=JobSource.objects.get_or_create(name=c['name']+' public API',defaults={'access_method':p,'base_url':c['url']})
  if src.access_method==p and src.base_url==c['url']:SourceEvidence037.objects.get_or_create(source=src)

def next_checkpoint(result,old,blocked):
 return old if blocked else result.get('aggregator_checkpoint',{})


def fetch_batch(cfg,t,checkpoint=None,first=None):
 if cfg['provider']=='himalayas':
  # Alternate a targeted entry-level walk and the wider feed; keep each query cursor independent.
  checkpoint=checkpoint or {}
  checkpoint={'page':1,'targeted':True} if 'targeted' not in checkpoint else checkpoint
  first=None # approval probes are not a pagination cursor
 result=first if first is not None and not checkpoint else fetch_page(cfg,t,checkpoint)
 next_cp=result.get('aggregator_checkpoint',{})
 if cfg['provider']=='himalayas' and next_cp.get('page')==1:
  result['aggregator_checkpoint']={'page':1,'targeted':not bool(next_cp.get('targeted'))};return result
 if t.budget-t.requests<4 or not next_cp or next_cp=={'page':1}:return result
 try: second=fetch_page(cfg,t,next_cp)
 except FetchError as exc:
  if str(exc) in ('HTTP 401','HTTP 403','HTTP 451'):raise
  return {**result,'partial':True,'errors':[type(exc).__name__]}
 end=second['aggregator_checkpoint']
 if cfg['provider']=='himalayas' and end.get('page')==1:end={'page':1,'targeted':not bool(end.get('targeted'))}
 return {'candidates':result['candidates']+second['candidates'],'raw_count':result['raw_count']+second['raw_count'],'errors':[],'aggregator_checkpoint':end}
