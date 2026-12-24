"""Bounded schema.org discovery only. Never establishes eligibility or permission."""
import json
from html.parser import HTMLParser
from urllib.parse import urljoin,urlunsplit
from .source_fetch051 import MAX_BYTES,validate_url
from .discovery053 import category

TYPES={'Grant','MonetaryGrant','EducationalOccupationalProgram','Scholarship','ResearchProject','Course','Event'}
class Structured(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.active=False;self.parts=[];self.blocks=[];self.size=0
    def handle_starttag(self,tag,attrs):
        if tag=='script' and dict(attrs).get('type','').lower().split(';')[0].strip()=='application/ld+json' and len(self.blocks)<20:
            self.active=True;self.parts=[];self.size=0
    def handle_data(self,data):
        if self.active:
            self.size+=len(data)
            if self.size<=200000:self.parts.append(data)
    def handle_endtag(self,tag):
        if tag=='script' and self.active:
            if self.size<=200000:self.blocks.append(''.join(self.parts))
            self.active=False;self.parts=[]

def structured_rows(raw,base,hosts):
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:raise ValueError('Invalid page')
    validate_url(base,hosts);parser=Structured();parser.feed(raw.decode('utf-8'));rows=[];seen=set()
    for block in parser.blocks:
        try:root=json.loads(block)
        except (ValueError,RecursionError):continue
        queue=[root];visited=0
        while queue and visited<1000 and len(rows)<100:
            node=queue.pop();visited+=1
            if isinstance(node,list):queue.extend(node[:200]);continue
            if not isinstance(node,dict):continue
            for key in ('@graph','itemListElement','item','mainEntity'):
                if key in node:queue.append(node[key])
            types=node.get('@type',[]);types=[types] if isinstance(types,str) else types
            if not isinstance(types,list) or not any(isinstance(t,str) and t.rsplit('/',1)[-1] in TYPES for t in types):continue
            title=node.get('name',node.get('headline'));url=node.get('url',node.get('@id'))
            if not isinstance(title,str) or not isinstance(url,str):continue
            title=' '.join(title.split());kind=category(title)
            if not kind or not 12<=len(title)<=200 or '<' in title or '>' in title or url.startswith('#'):continue
            try:
                u=validate_url(urljoin(base,url),hosts);url=urlunsplit(('https',u.hostname,u.path or '/',u.query,''))
            except (ValueError,TypeError):continue
            if len(url)>1000 or url in seen:continue
            seen.add(url);rows.append(dict(title=title,source_url=url,category=kind,evidence='Unverified structured publisher lead; independent official-page review required.',deadline=None))
    return rows


def same_page_detail(raw,base,hosts,title):
    """Exact same-page schema detail text; never synthesize dates or eligibility.
    Used only on independently authorized, freshly retrieved official pages.
    Multiple conflicting matched descriptions are rejected.
    """
    import re
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:return []
    def key(url):
        parsed=validate_url(url,hosts)
        return (parsed.hostname,parsed.path.rstrip('/') or '/',parsed.query)
    def normalized(value):return ' '.join(re.findall(r'\w+',value.casefold()))
    official=key(base);parser=Structured();parser.feed(raw.decode('utf-8'));matches=set()
    for block in parser.blocks:
        try:root=json.loads(block)
        except (ValueError,RecursionError):continue
        todo=[root];count=0
        while todo and count<1000:
            node=todo.pop();count+=1
            if isinstance(node,list):todo.extend(node[:200]);continue
            if not isinstance(node,dict):continue
            for name in ('@graph','mainEntity','itemListElement','item'):
                if name in node:todo.append(node[name])
            kinds=node.get('@type',[]);kinds=[kinds] if isinstance(kinds,str) else kinds
            if not isinstance(kinds,list) or not any(isinstance(t,str) and t.rsplit('/',1)[-1] in TYPES for t in kinds):continue
            name=node.get('name',node.get('headline'));url=node.get('url',node.get('@id'));desc=node.get('description')
            if not all(isinstance(x,str) for x in (name,url,desc)) or normalized(name)!=normalized(title) or not 20<=len(desc)<=12000:continue
            # Reject HTML and control characters rather than interpret embedded markup.
            if '<' in desc or '>' in desc or any(ord(c)<32 and c not in '\r\n\t' for c in desc):continue
            try:
                if url.startswith('#') or key(urljoin(base,url))!=official:continue
            except (ValueError,TypeError):continue
            matches.add(tuple(' '.join(x.split()) for x in desc.splitlines() if x.strip()))
    if len(matches)!=1:return []
    return [title,*next(iter(matches))]
