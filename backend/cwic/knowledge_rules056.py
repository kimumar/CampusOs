"""Bounded publisher-reported news; authorization is explicit, never inferred from RSS availability."""
import hashlib,json,re,unicodedata
from datetime import datetime,timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
from xml.etree import ElementTree as ET
from .source_fetch051 import validate_url,MAX_BYTES
from .insight_rules056 import valid_brief
from .discovery053 import clean_text

MAX_FEEDS=4
MAX_ITEMS=50
SNAPSHOT_AGE=timedelta(hours=6)

def timestamp(value):
    if not isinstance(value,str):raise ValueError('Timestamp required')
    try:dt=datetime.fromisoformat(value.replace('Z','+00:00'))
    except ValueError:dt=parsedate_to_datetime(value)
    if dt.tzinfo is None or dt.utcoffset() is None:raise ValueError('Explicit timezone required')
    return dt

def policy(raw,now):
    if not raw:return []
    entries=json.loads(raw)
    if not isinstance(entries,list) or len(entries)>MAX_FEEDS:raise ValueError('Invalid feed configuration')
    result=[];seen=set()
    for row in entries:
        if not isinstance(row,dict):raise ValueError('Invalid publisher declaration')
        name,feed,permission,until,kind=(row.get(k) for k in ('publisher','feed','permission_url','permission_until','kind'))
        if not isinstance(name,str) or not 1<=len(name)<=60 or any(ord(c)<32 for c in name):raise ValueError('Invalid publisher')
        if not isinstance(feed,str) or not isinstance(permission,str) or kind not in ('json','feed') or row.get('redistribute_short_text') is not True:raise ValueError('Explicit short-text permission required')
        host=urlsplit(feed).hostname
        if not host:raise ValueError('Publisher host required')
        validate_url(feed,{host});validate_url(permission,{host})
        if feed in seen:raise ValueError('Duplicate feed')
        seen.add(feed)
        expires=timestamp(until)
        if expires<=now:continue
        key=hashlib.sha256(feed.encode()).hexdigest()
        grant=hashlib.sha256(json.dumps([name,feed,permission,until,kind,True],separators=(',',':')).encode()).hexdigest()
        result.append(dict(key=key,grant=grant,publisher=name,feed=feed,host=host,kind=kind,permission_url=permission,until=expires))
    return result

def canonical(url,host):
    u=validate_url(url,{host})
    query=urlencode([(k,v) for k,v in parse_qsl(u.query,keep_blank_values=True) if not (k.lower().startswith('utm_') or k.lower() in {'fbclid','gclid'})])
    return urlunsplit(('https',u.hostname,u.path or '/',query,''))

def normal(value):
    return ' '.join(unicodedata.normalize('NFKC',value).casefold().split())

def entries(raw,kind):
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:raise ValueError('Feed size')
    if kind=='json':
        data=json.loads(raw)
        if not isinstance(data,dict) or not isinstance(data.get('insights'),list):raise ValueError('Invalid insight feed')
        if len(data['insights'])>1000:raise ValueError('Feed too large')
        return data['insights'][:MAX_ITEMS]
    text=raw.decode('utf-8-sig')
    if '\x00' in text or re.search(r'<!\s*(?:DOCTYPE|ENTITY)',text,re.I):raise ValueError('Unsafe feed XML')
    root=ET.fromstring(text);ns='{http://www.w3.org/2005/Atom}'
    if root.tag=='rss':items=root.findall('./channel/item')
    elif root.tag==ns+'feed':items=root.findall(ns+'entry')
    else:raise ValueError('Unsupported feed')
    if len(items)>1000:raise ValueError('Feed too large')
    rows=[]
    for item in items[:MAX_ITEMS]:
        atom=item.tag==ns+'entry'
        def field(k):return item.findtext((ns if atom else '')+k) or ''
        url=next((x.get('href','') for x in item.findall(ns+'link') if x.get('rel','alternate')=='alternate'),'') if atom else field('link')
        # Do not infer publication from a modified/updated timestamp.
        published=field('published') if atom else field('pubDate')
        rows.append(dict(title='Publisher report',body=clean_text(field('title')),source_url=url,published_at=published))
    return rows

def parse(raw,grant,now):
    rows=[];rejected=0;urls=set();bodies=set()
    for item in entries(raw,grant['kind']):
        try:
            if not isinstance(item,dict):raise ValueError('Invalid row')
            title=item.get('title');body=item.get('body')
            url=canonical(item.get('source_url'),grant['host'])
            published=timestamp(item.get('published_at'))
            expires=min(published+timedelta(hours=48),grant['until'])
            if not valid_brief(title,body,grant['publisher'],url,published,expires,now):raise ValueError('Invalid or stale brief')
            key=normal(body)
            if url in urls or key in bodies:continue
            urls.add(url);bodies.add(key)
            rows.append(dict(title=title,body=body,publisher=grant['publisher'],source_url=url,published_at=published.isoformat(),expires_at=expires.isoformat(),kind='publisher_report'))
        except (ValueError,TypeError,AttributeError,OverflowError):rejected+=1
    return rows,rejected

def eligible(snapshot,grant,now):
    return snapshot.grant==grant['grant'] and snapshot.status=='ok' and now-SNAPSHOT_AGE<=snapshot.checked_at<=now and grant['until']>now

def visible_rows(rows,now):
    valid=[]
    for row in rows:
        try:
            published=timestamp(row['published_at']);expires=timestamp(row['expires_at'])
            if valid_brief(row['title'],row['body'],row['publisher'],row['source_url'],published,expires,now):valid.append((published,row))
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):continue
    result=[];urls=set();bodies=set()
    for _,row in sorted(valid,key=lambda pair:pair[0],reverse=True):
        if row['source_url'] in urls or normal(row['body']) in bodies:continue
        urls.add(row['source_url']);bodies.add(normal(row['body']));result.append(row)
    return result
