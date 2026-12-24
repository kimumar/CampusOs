"""Explicit published policy evidence; no permission inferred from a public URL.
Exact document licences never authorize other pages, media, or third-party text.
"""
import hashlib
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit
from .source_fetch051 import validate_url, MAX_BYTES
from .publisher_directory_rules056 import document, host_name, manifest_rows

LICENSES = {'https://creativecommons.org/licenses/by/4.0/':'CC BY 4.0',
            'https://creativecommons.org/publicdomain/zero/1.0/':'CC0 1.0'}
EXCLUDED = 'Excluded automatically: '
PROBE_PENDING = 'Automatic policy discovery scheduled'

class Licence(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.head=False; self.links=[]; self.text=[]; self.hidden=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='head':self.head=True
        if tag in ('script','style','template'):self.hidden+=1
        if self.head and not self.hidden and tag=='link' and 'license' in (a.get('rel') or '').lower().split():self.links.append(a.get('href') or '')
    def handle_endtag(self,tag):
        if tag=='head':self.head=False
        if tag in ('script','style','template'):self.hidden=max(0,self.hidden-1)
    def handle_data(self,data):
        if not self.hidden:self.text.append(data)

def exact_page_license(raw):
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:return None
    p=Licence();p.feed(raw.decode('utf-8'));licenses=set(p.links)
    if len(licenses)!=1:return None
    license_url=next(iter(licenses))
    if license_url not in LICENSES:return None
    text=' '.join(' '.join(p.text).casefold().split())
    # Contradictory explicit restrictions fail closed, including paid-link restrictions.
    if re.search(r'\b(?:all rights reserved|non[- ]commercial (?:use|purposes) only|no (?:automated (?:access|retrieval)|scraping|redistribution|commercial use)|(?:scraping|automated (?:access|retrieval)|commercial use|redistribution) (?:is )?(?:prohibited|forbidden|not permitted)|(?:charge|charging) .*?(?:click|link).*?permission|third[- ]party (?:copyright|content|rights))\b',text):return None
    return license_url

def policy_key(url,mode):return hashlib.sha256(('cw-r82:'+mode+':'+url).encode()).hexdigest()

def direct_manifest(raw,host,now):
    host=host_name(host);data=document(raw)
    # Identity is asserted by the publisher's exact TLS host, not a search result.
    if not isinstance(data,dict) or not isinstance(data.get('publisher'),str):raise ValueError('Invalid publisher identity')
    return manifest_rows(raw,{'host':host,'publisher':data['publisher'],'manifest_url':'https://'+host+'/.well-known/campuswalk-career.json'},now)

def page_policy(url,license_url,expiry):
    host=host_name(urlsplit(url).hostname);validate_url(url,{host})
    if license_url not in LICENSES:raise ValueError('Unsupported document license')
    # Keep exact scope, including query identity. No host-wide implicit grant.
    return {'domain':'opportunities','publisher':host,'host':host,'path_prefix':'/',
            'permission_url':url,'basis':'Exact document '+LICENSES[license_url]+' license; factual metadata and source link only.',
            'expiry':expiry,'digest':policy_key(url+'|'+license_url,'page-license'),
            'seeds':[{'url':url,'format':'hub'}],'exact_url_r82':url,'license_url_r82':license_url}
