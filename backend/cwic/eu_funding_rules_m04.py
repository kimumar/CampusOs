"""Public SEDIA search contract, conservative grant discovery only."""
import json,re,secrets
from datetime import datetime, timezone
from urllib.parse import urlencode
from .source_fetch051 import MAX_BYTES
HOST='api.tech.ec.europa.eu'
PATH='/search-api/prod/rest/search'
ORIGIN='https://api.tech.ec.europa.eu/search-api/prod/rest/search'
TOPIC='https://ec.europa.eu/info/funding-tenders/opportunities/portal/screen/opportunities/topic-details/'
QUERIES=('Africa','Nigeria','education','research mobility','students','Erasmus')
PAGE_SIZE=20
MAX_PAGE=10

def request_parts(term,page):
    if term not in QUERIES or type(page) is not int or not 1<=page<=MAX_PAGE:raise ValueError('Invalid EU search cursor')
    boundary='campuswalk'+secrets.token_hex(16)
    fields={'query':{'bool':{'must':[{'terms':{'type':['1']}},{'terms':{'status':['31094501','31094502']}}]}},'languages':['en']}
    body=b''.join((f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="blob"\r\nContent-Type: application/json\r\n\r\n'+json.dumps(value,separators=(',',':'))+'\r\n').encode() for name,value in fields.items())+f'--{boundary}--\r\n'.encode()
    return PATH+'?'+urlencode({'apiKey':'SEDIA','text':term,'pageSize':PAGE_SIZE,'pageNumber':page}),body,{'Content-Type':'multipart/form-data; boundary='+boundary,'Accept':'application/json','Accept-Encoding':'identity','User-Agent':'CampusWalkPublicSource/1'}

def leads(raw,now):
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:raise ValueError('Oversize EU response')
    payload=json.loads(raw)
    if not isinstance(payload,dict) or not isinstance(payload.get('results'),list) or len(payload['results'])>PAGE_SIZE:raise ValueError('Invalid EU search result')
    rows=[];seen=set()
    for item in payload['results']:
        m=item.get('metadata') if isinstance(item,dict) else None
        if not isinstance(m,dict):continue
        def one(k):
            v=m.get(k);return v[0] if isinstance(v,list) and len(v)==1 and isinstance(v[0],str) else ''
        identifier,title=one('identifier'),one('title')
        if one('type')!='1' or one('status') not in ('31094501','31094502') or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{2,159}',identifier):continue
        if not 12<=len(title.strip())<=240 or '<' in title or '>' in title:continue
        # A past, missing or ambiguous deadline must not enter this lane.
        dates=m.get('deadlineDate');valid=[]
        if not isinstance(dates,list) or len(dates)>20:continue
        for date in dates:
            try:
                d=datetime.fromisoformat(date.replace('Z','+00:00'))
                if d.tzinfo is None:continue
                valid.append(d)
            except (ValueError,AttributeError,TypeError):continue
        if not valid or max(valid)<=now or identifier in seen:continue
        seen.add(identifier);rows.append((TOPIC+identifier,' '.join(title.split())[:150]))
    return rows,len(payload['results'])==PAGE_SIZE

def next_cursor(term,page,more):
    if more and page<MAX_PAGE:return term,page+1
    return QUERIES[(QUERIES.index(term)+1)%len(QUERIES)],1
