"""Pure listing pricing, optional creative and immutable paid-period rules."""
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
import re

LISTING_KINDS=frozenset(('campus_business','event'))
DEFAULT_RATE={'amount_kobo':700000,'days':5}
TEXT_LIMITS={'headline':120,'description':1200,'business_name':160,'cta_label':60,'phone':40,'whatsapp':40,'email':254,'location':240,'venue':240,'category':80,'event_date':40,'event_end':40,'cta_url':1200,'website':1200}
MEDIA_FIELDS=('image','video','logo')
CONTACT_FIELDS=('phone','whatsapp','email','website','cta_url','location','venue')

def rate(amount,days):
    if type(amount) is not int or not 1<=amount<=10**12 or type(days) is not int or not 1<=days<=365:raise ValueError('Invalid listing rate')
    return {'amount_kobo':amount,'days':days}

def quote_current(terms,current,revision):
    return terms.get('listing_rate_revision')==revision and all(terms.get(k)==v for k,v in current.items())

def aware(value):
    if isinstance(value,str):value=datetime.fromisoformat(value.replace('Z','+00:00'))
    if not isinstance(value,datetime) or value.utcoffset() is None:raise ValueError('Timezone-aware date required')
    return value.astimezone(timezone.utc)

def paid_window(now,days,event_end=None):
    now=aware(now);rate(1,days)
    end=now+timedelta(seconds=days*86400)
    if event_end:end=min(end,aware(event_end))
    if end<=now:raise ValueError('Event relevance has ended')
    return now.isoformat(),end.isoformat()

def visible_period(data,now):
    if data.get('listing_rate_revision') is not None and not data.get('published_at'):return False
    return aware(data['starts_at'])<=aware(now)<aware(data['ends_at'])

def link(value):
    p=urlsplit(value)
    if p.scheme!='https' or not p.hostname or p.username or p.password or any(c.isspace() for c in value) or p.port not in (None,443):raise ValueError('Public HTTPS link required')
    import ipaddress
    try:ipaddress.ip_address(p.hostname)
    except ValueError:pass
    else:raise ValueError('IP links prohibited')
    if '.' not in p.hostname or p.hostname.lower().endswith(('.local','.internal','.localhost')):raise ValueError('Public hostname required')
    return value

def creative(raw,media=None):
    if not isinstance(raw,dict):raise ValueError('Invalid creative')
    data={}
    for field,limit in TEXT_LIMITS.items():
        v=raw.get(field,'')
        if not isinstance(v,str) or len(v)>limit or any(ord(c)<32 and c not in '\n\t' for c in v):raise ValueError('Invalid creative field')
        v=v.strip()
        if v:
            if field in ('website','cta_url'):v=link(v)
            if field in ('event_date','event_end'):v=aware(v).isoformat()
            if field in ('phone','whatsapp') and not re.fullmatch(r'\+?[0-9 ()-]{5,40}',v):raise ValueError('Invalid contact number')
            if field=='email' and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v):raise ValueError('Invalid contact email')
            data[field]=v
    if data.get('event_date') and data.get('event_end') and aware(data['event_date'])>aware(data['event_end']):raise ValueError('Invalid event schedule')
    if any(data.get(k) for k in CONTACT_FIELDS) and raw.get('contact_consent') is not True:raise ValueError('Public contact consent required')
    if raw.get('contact_consent') is True:data['contact_consent']=True
    for k,v in (media or {}).items():
        if k not in MEDIA_FIELDS or not isinstance(v,dict) or not re.fullmatch(r'[a-f0-9]{32}\.(jpg|mp4)',str(v.get('name',''))):raise ValueError('Invalid private media reference')
        data[k]=v
    return data

def meaningful(data):
    return any(data.get(k) for k in ('headline','description','image','video','logo'))


def publication_window(data,now):
    if data.get('listing_rate_revision') is None or data['state']!='approved' or data.get('published_at'):
        raise ValueError('Already published or not an approved listing')
    if aware(data['starts_at'])>aware(now):raise ValueError('Requested publication start has not arrived')
    event_end=(data['creative'].get('event_end') or data['creative'].get('event_date')) if data['terms']['kind']=='event' else None
    return paid_window(now,data['terms']['days'],event_end)
