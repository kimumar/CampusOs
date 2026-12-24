"""Provider-specific research leads. Never establishes reuse rights or publication eligibility."""
import json,re
from html.parser import HTMLParser
from urllib.parse import urlsplit,urljoin,urlencode
from .source_fetch051 import MAX_BYTES,validate_url
from .discovery053 import category
from .eu_funding_rules_m04 import TOPIC,HOST,PATH,leads

class ResearchLinks(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.href=None;self.parts=[];self.rows=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a':self.href=dict(attrs).get('href');self.parts=[]
    def handle_data(self,data):
        if self.href and len(self.parts)<30:self.parts.append(data[:300])
    def handle_endtag(self,tag):
        if tag=='a' and self.href:
            if len(self.rows)<1000:self.rows.append((self.href,' '.join(' '.join(self.parts).split())))
            self.href=None;self.parts=[]

def euraxess_rows(raw,base,hosts):
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:return []
    if urlsplit(base).hostname!='euraxess.ec.europa.eu' or not urlsplit(base).path.startswith('/jobs'):return []
    validate_url(base,hosts);parser=ResearchLinks();parser.feed(raw.decode('utf-8'));rows=[];seen=set()
    for href,title in parser.rows:
        try:
            url=urljoin(base,href);u=validate_url(url,hosts)
            if u.hostname!='euraxess.ec.europa.eu' or not re.fullmatch(r'/jobs/[0-9]{3,12}',u.path) or u.query or url in seen:continue
        except (ValueError,TypeError):continue
        if not 12<=len(title)<=200 or not re.search(r'\b(?:research grant|studentship|doctoral fellowship|PhD scholarship|research fellowship|funded PhD|doctoral scholarship|postgraduate scholarship)\b',title,re.I):continue
        kind=category(title) or 'research';seen.add(url);rows.append(dict(title=title,source_url=url,category=kind,evidence='EURAXESS official research lead; eligibility and deadline require independent verification.',deadline=None))
    return rows

def eu_topic_request(url):
    u=validate_url(url,{'ec.europa.eu'});prefix=urlsplit(TOPIC).path
    if u.query or not u.path.startswith(prefix):raise ValueError('Not an EU topic detail URL')
    ident=u.path[len(prefix):]
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{2,159}',ident):raise ValueError('Invalid identifier')
    return ident, PATH+'?'+urlencode({'apiKey':'SEDIA','text':'"'+ident+'"','pageSize':20,'pageNumber':1})

def eu_topic_row(raw,url,now):
    ident,_=eu_topic_request(url);rows,_=leads(raw,now)
    exact=[(u,t) for u,t in rows if u==TOPIC+ident]
    if len(exact)!=1:return []
    return [dict(title=exact[0][1],source_url=url,category=category(exact[0][1]) or 'research',evidence='Exact official EU topic identifier; independent official-page eligibility verification required.',deadline=None)]
