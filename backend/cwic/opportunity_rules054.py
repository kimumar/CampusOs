"""Conservative automatic official-page verification; uncertain claims remain review-only."""
import re,hashlib
from datetime import datetime,timezone,timedelta
from html.parser import HTMLParser
from .source_fetch051 import validate_url,resolve_public,PinnedConnection,MAX_BYTES
import time

class Page(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.hidden=0;self.h1=[];self.heading=None
    def handle_starttag(self,tag,attrs):
        if tag in {'script','style','nav','footer','header','template','noscript'}:self.hidden+=1
        if not self.hidden and tag=='h1':self.heading=[]
        if not self.hidden and tag in {'p','li','div','h1','h2','h3','br','tr','section'}:self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag=='h1' and self.heading is not None:
            self.h1.append(' '.join(' '.join(self.heading).split()));self.heading=None
        if tag in {'script','style','nav','footer','header','template','noscript'}:self.hidden=max(0,self.hidden-1)
        if not self.hidden and tag in {'p','li','div','h1','h2','h3','tr','section'}:self.parts.append('\n')
    def handle_data(self,data):
        if not self.hidden:
            self.parts.append(data)
            if self.heading is not None:self.heading.append(data)
    def lines(self):return [' '.join(x.split()) for x in ''.join(self.parts).splitlines() if x.strip()]

def assess(raw,title,now,*,official_url=None,hosts=None,recovery_quote=None):
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES or now.tzinfo is None:raise ValueError('Invalid page')
    p=Page();p.feed(raw.decode('utf-8'));lines=p.lines();digest=hashlib.sha256(raw).hexdigest()
    if official_url and hosts:
        from .structured_opportunities_m04 import same_page_detail
        # Add only original, exact-page text. Visible contradictions still win.
        detail=same_page_detail(raw,official_url,hosts,title)
        if detail:lines=list(dict.fromkeys([*lines,*detail]))
    if recovery_quote is not None:
        from .career_ai_rules_r139 import augment
        evidence=career_visible_text(raw,title)
        # Require the exact wrapped clause in both the title-bound visible page
        # and the original assessment lines; structured evidence cannot supply
        # a substitute or a model-invented fact.
        augment(evidence,recovery_quote)
        augment('\n'.join(lines),recovery_quote)
        lines.append(recovery_quote)
    text='\n'.join(lines)
    from .career_rules056 import funding
    def result(reason,**kw):return dict(status='review',reason=reason,content_sha256=digest,eligibility_excerpt='',deadline_excerpt='',deadline=None,funding_status='unknown',funding_excerpt='')|kw
    # Prevent the common case where a generic homepage/news page is mistaken for a listing.
    normalize=lambda x:' '.join(re.findall(r'\w+',x.casefold()))
    if len(normalize(title))<10 or normalize(title) not in normalize(text):return result('Listing title not found on official page')
    if p.heading is not None or (p.h1 and (len(p.h1)!=1 or normalize(p.h1[0])!=normalize(title))) or any(re.search(r'^(?:related|other|recommended|similar) (?:opportunities|scholarships|programmes|programs|jobs)\b',line,re.I) for line in lines):return result('Mixed or ambiguous listing identity requires review')
    from .opportunity_semantics056 import eligibility as eligible_lines, deadlines as parse_deadlines, AUDIENCE, CLOSED, FEE, rolling_excerpt, fee_text
    if re.search(CLOSED,text,re.I) or re.search(FEE,fee_text(text),re.I) or (recovery_quote is not None and (re.search(CLOSED,' '.join(text.split()),re.I) or re.search(FEE,fee_text(' '.join(text.split())),re.I))):return result('Closure, eligibility restriction or fee requires review')
    eligibility=eligible_lines(lines)
    deadlines,ambiguous=parse_deadlines(lines)
    if ambiguous:return result('Conflicting or ambiguous application deadline requires review')
    unique={d for d,_ in deadlines};rolling=rolling_excerpt(lines)
    if rolling and not deadlines:
        deadline=None;deadline_excerpt=rolling
    elif len(unique)==1 and not rolling:
        deadline=deadlines[0][0];deadline_excerpt=deadlines[0][1]
        if deadline<=now:return result('Explicit deadline expired',status='expired',deadline=deadline,deadline_excerpt=deadline_excerpt)
        if deadline>now+timedelta(days=550):return result('Deadline outside bounded review horizon')
    else:return result('No single explicit application deadline or current rolling intake')
    if not eligibility:return result('Nigeria eligibility not explicitly confirmed',deadline=deadline,deadline_excerpt=deadline_excerpt)
    if not re.search(AUDIENCE,text,re.I):return result('Student or early-career audience not explicit',deadline=deadline)
    funding_status,funding_excerpt=funding(lines)
    return result('Explicit official page evidence; individual eligibility still requires review',status='confirmed',deadline=deadline,eligibility_excerpt=eligibility[0],deadline_excerpt=deadline_excerpt,funding_status=funding_status,funding_excerpt=funding_excerpt)

def career_visible_text(raw,title):
    """Select only title-bound main/article text and reject ambiguous sections."""
    from campus_gigs.beginner_rules_r82 import VisibleVacancy
    from .career_ai_rules_r139 import evidence_text
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:raise ValueError('Invalid public page')
    p=VisibleVacancy();p.feed(raw.decode('utf-8'))
    normalize=lambda x:' '.join(re.findall(r'\w+',x.casefold()))
    if p.invalid or p.stack or len(p.headings)!=1 or normalize(p.headings[0])!=normalize(title):raise ValueError('No title-bound visible evidence')
    lines=[' '.join(x.split()) for x in ''.join(p.parts).splitlines() if x.strip()]
    if any(re.search(r'^(?:related|other|recommended|similar) (?:opportunities|scholarships|programmes|programs|jobs)',x,re.I) for x in lines):raise ValueError('Mixed listings')
    return evidence_text('\n'.join(lines))

def fetch_page(url,hosts,*,scope=None):
    from .shared_source055n import retrieve
    return retrieve(url,hosts,'page',fresh=True,scope=scope)
