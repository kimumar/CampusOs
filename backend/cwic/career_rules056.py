"""Pure review-only opportunity discovery and evidence helpers; no network calls."""
import re
from html.parser import HTMLParser
from urllib.parse import urljoin,urlunsplit
from .source_fetch051 import validate_url,MAX_BYTES
from .discovery053 import category

FUNDING_LABELS={'fully_funded':'Explicit fully funded wording','partially_funded':'Explicit partial funding wording','stipend':'Explicit stipend wording','self_funded':'Explicit self-funded wording','unknown':'Funding not confirmed'}

def funding(lines):
    hits={}
    patterns={'fully_funded':r'fully[- ]funded|full funding|all tuition (?:fees )?(?:and living costs|and living expenses) (?:are )?covered|covers (?:all |full )?tuition(?: fees)? and living (?:expenses|costs)|tuition(?: fees)? and living (?:expenses|costs) (?:are |will be )?fully covered', 'partially_funded':r'partially[- ]funded|partial funding|partial tuition (?:waiver|award|scholarship)|tuition[- ]only scholarship|tuition (?:fee )?waiver|fee waiver|tuition discount|travel grant|travel support|conference travel support|accommodation support', 'stipend':r'(?:monthly|annual|living|weekly) stipend|stipend (?:of|is provided)|(?:monthly|annual) living allowance', 'self_funded':r'self[- ]funded|no funding (?:is )?(?:available|provided)|participants (?:must|will) cover (?:their )?own expenses'}
    for line in lines:
        if not 1<=len(line)<=400:continue
        if any(re.search(pattern,line,re.I) for pattern in patterns.values()) and re.search(r'\b(?:may|might|could|previously|example|subject to|not|unless|if|up to|competitive|some applicants|other programmes?)\b|\?',line,re.I):return 'unknown',''
        for key,pattern in patterns.items():
            if re.search(pattern,line,re.I):hits.setdefault(key,line)
    # A stipend does not contradict a full/partial award; all other conflicting classifications require review.
    primary=set(hits)-{'stipend'}
    if len(primary)>1 or ('self_funded' in primary and 'stipend' in hits):return 'unknown',''
    key=next(iter(primary)) if primary else ('stipend' if 'stipend' in hits else 'unknown')
    return key,hits.get(key,'')

class Hub(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.anchors=[];self.feeds=[];self.current=None;self.hidden=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ('script','style','template','noscript'):self.hidden+=1
        if self.hidden:return
        if tag=='a' and len(self.anchors)<1000:self.current=[a.get('href') or '',[]]
        if tag=='link' and 'alternate' in (a.get('rel') or '').lower().split() and a.get('type') in ('application/rss+xml','application/atom+xml') and len(self.feeds)<20:self.feeds.append(a.get('href') or '')
    def handle_data(self,data):
        if self.current and not self.hidden and len(self.current[1])<50:self.current[1].append(data[:400])
    def handle_endtag(self,tag):
        if tag in ('script','style','template','noscript'):self.hidden=max(0,self.hidden-1)
        if tag=='a' and self.current:
            self.anchors.append(self.current);self.current=None

def hub_candidates(raw,base,hosts,*,limit=100):
    if type(limit) is not int or not 1<=limit<=1000:raise ValueError("Invalid hub candidate limit")
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:raise ValueError('Invalid hub')
    validate_url(base,hosts); p=Hub();p.feed(raw.decode('utf-8'))
    def safe(value):
        if not value or value.startswith('#'):return None
        try:
            u=validate_url(urljoin(base,value),hosts)
            url=urlunsplit(('https',u.hostname,u.path or '/',u.query,''))
            return url if len(url)<=1000 and url!=base else None
        except (ValueError,TypeError):return None
    rows=[];seen=set()
    for href,parts in p.anchors:
        title=' '.join(' '.join(parts).split());kind=category(title);url=safe(href)
        if not url or url in seen or not kind or not 12<=len(title)<=200:continue
        seen.add(url);rows.append(dict(title=title,source_url=url,category=kind,evidence='Unverified title on approved opportunity hub; official page review required.',deadline=None))
        if len(rows)>=limit:break
    return rows,list(dict.fromkeys(x for x in map(safe,p.feeds) if x))[:10]

def directory_leads(raw,base,permitted):
    """Extract explicit directory/hub navigation and feed leads, not arbitrary links."""
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:raise ValueError("Invalid hub")
    p=Hub();p.feed(raw.decode("utf-8"));found={}
    for href in p.feeds:
        if href and permitted(urljoin(base,href)):found[urljoin(base,href)]="feed"
    for href,parts in p.anchors:
        title=" ".join(" ".join(parts).split())
        if re.fullmatch(r"(?:all |view all |browse |current |latest |open |available |find |search )?(?:scholarships|funding opportunities|opportunities|grants|fellowships|competitions|research opportunities|student opportunities|training programmes|academic opportunities|awards|funding calls|open calls|calls for applications|bursaries|student grants|research funding|student mobility|training opportunities|summer schools|student competitions|scholarship opportunities|fellowship opportunities)(?: for students)?",title,re.I):
            url=urljoin(base,href)
            if href and url!=base and permitted(url):found.setdefault(url,"hub")
    return list(found.items())[:10]

def recommendation_order(status,deadline,pk):
    from datetime import datetime,timezone
    return ({'academic_match':0,'cgpa_review_required':1,'criteria_incomplete':2,'profile_unverified':3}.get(status,4),deadline or datetime.max.replace(tzinfo=timezone.utc),pk)
