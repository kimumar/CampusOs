"""Bounded official public RSS/Atom discovery. Candidate discovery is not verification.
Only explicitly authorized feeds and hosts. No third-party paid search calls.
"""
from html.parser import HTMLParser
from xml.etree import ElementTree as ET
import re
from urllib.parse import urlsplit,urlunsplit
from .source_fetch051 import validate_url,resolve_public,PinnedConnection,MAX_BYTES
import time

CATEGORIES=(('scholarship',r'\bscholarships?\b'),('fellowship',r'\bfellowships?\b'),('grant',r'\bgrants?\b'),('hackathon',r'\bhackathons?\b'),('competition',r'\bcompetitions?\b'),('certification',r'\b(?:free certification|free certificate)\b'),('exchange',r'\b(?:student exchange|exchange programme|exchange program)\b'),('research',r'\b(?:research opportunity|research internship|research studentship)\b'),('conference',r'\b(?:student conference|call for student papers)\b'),('entrepreneurship',r'\b(?:startup funding|entrepreneurship programme|entrepreneurship program)\b'),('innovation',r'\binnovation challenge\b'))
# Discovery signals are deliberately broad; official-page verification remains independent.
CATEGORIES += (
    ('scholarship',r'\b(?:bursar(?:y|ies)|tuition (?:award|waiver|assistance)|study award|educational award|financial aid|studentship)s?\b'),
    ('research',r'\b(?:summer research|research placement|research programme|research program|research traineeship|visiting researcher|research assistantship)\b'),
    ('competition',r'\b(?:essay contest|student contest|case challenge|pitch competition|olympiad|design challenge)\b'),
    ('exchange',r'\b(?:study abroad|academic mobility|international mobility|visiting student|summer school|winter school)\b'),
    ('certification',r'\b(?:free (?:online )?(?:course|training) with (?:a )?(?:free )?certificate|no[- ]cost certification)\b'),
    ('entrepreneurship',r'\b(?:accelerator programme|startup accelerator|business incubator|seed funding|entrepreneurship award)\b'),
    ('academic_development',r'\b(?:leadership programme|leadership program|mentorship programme|mentorship program|student training|graduate training|capacity building programme|professional development programme|youth leadership|funded workshop|bootcamp)\b'),
    ('innovation',r'\b(?:innovation award|innovation competition|innovation programme|technology challenge)\b'),
    ('scholarship',r'\b(?:tuition remission|maintenance award|fee waiver|study bursary|financial assistance for students)\b'),
    ('research',r'\b(?:undergraduate research experience|research summer school|visiting research student|research training placement)\b'),
    ('academic_development',r'\b(?:student development programme|student development program|career readiness programme|career readiness program|young professionals programme|young professionals program|student ambassador programme|student ambassador program)\b'),

)
# Additional academic funding and development language. These are discovery
# hints only; official-page eligibility, deadline, fee and funding checks remain
# independent and conservative.
CATEGORIES += (
    ('grant', r'\b(?:student travel grant|conference travel grant|research travel grant|research grant|student research grant|project grant|seed grant|innovation grant|conference grant)\b'),
    ('research', r'\b(?:doctoral studentship|research internship|summer research internship|undergraduate research assistantship|graduate research assistantship|research residency|research placement programme)\b'),
    ('conference', r'\b(?:student research conference|call for abstracts|call for papers|student symposium|academic symposium|conference bursary|conference travel support)\b'),
    ('competition', r'\b(?:essay competition|case competition|pitch contest|challenge prize|student innovation contest|design prize|academic olympiad)\b'),
    ('entrepreneurship', r'\b(?:student startup|student start[- ]up|student founder|youth entrepreneurship|student enterprise|venture fellowship|startup seed funding|business plan competition)\b'),
    ('academic_development', r'\b(?:summer institute|winter institute|student bootcamp|student masterclass|professional training course|academic skills programme|capacity[- ]building workshop|student leadership summit|youth leadership programme)\b'),
    ('certification', r'\b(?:professional certification programme|professional certificate course|industry certificate programme|micro[- ]credential|digital credential)\b'),
    ('exchange', r'\b(?:student mobility grant|international student mobility|visiting scholar programme|semester exchange|academic exchange scholarship)\b'),
)

# Broader discovery only. None of these phrases proves eligibility, funding or an open call.
CATEGORIES += (
    ('scholarship', r'\b(?:education support award|undergraduate funding award|study financing award|doctoral funding competition|merit award for students|student financial support)\b'),
    ('fellowship', r'\b(?:early[- ]career fellowship|visiting fellowship|research fellows? programme|student fellows? programme)\b'),
    ('research', r'\b(?:research experience for undergraduates|summer undergraduate research|research attachment|student research placement|doctoral training opportunity)\b'),
    ('academic_development', r'\b(?:student capacity building|student leadership academy|youth skills academy|graduate skills programme|student professional development|student training academy|career development workshop)\b'),
    ('competition', r'\b(?:student innovation prize|student challenge award|case study contest|engineering design contest|student business challenge|student debate tournament)\b'),
    ('exchange', r'\b(?:semester abroad|student mobility programme|academic exchange programme|visiting undergraduate programme)\b'),
    ('entrepreneurship', r'\b(?:student venture accelerator|youth business incubator|student enterprise fund|student founder programme)\b'),
    ('conference', r'\b(?:undergraduate research symposium|graduate research symposium|student academic congress|student paper presentation)\b'),
)

class TextParser(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.hidden=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','template'):self.hidden+=1
    def handle_endtag(self,tag):
        if tag in ('script','style','template'):self.hidden=max(0,self.hidden-1)
    def handle_data(self,data):
        if not self.hidden:self.parts.append(data)
    def text(self):return ' '.join(' '.join(self.parts).split())

def clean_text(raw):
    parser=TextParser();parser.feed(raw);return parser.text()

def category(title):
    for name,pattern in CATEGORIES:
        if re.search(pattern,title,re.I):return name
    return None

def parse_feed(raw,hosts,*,classify=category,allow_title_only=False):
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:raise ValueError('Feed exceeds bound')
    # Reject DTD and entity declarations before parsing; UTF-8 only, no encoded bypass.
    text=raw.decode('utf-8-sig')
    if '\x00' in text or re.search(r'<!\s*(?:DOCTYPE|ENTITY)',text,re.I):raise ValueError('Unsafe feed XML')
    root=ET.fromstring(text)
    atom='{http://www.w3.org/2005/Atom}'
    if root.tag=='rss': entries=root.findall('./channel/item')
    elif root.tag==atom+'feed':entries=root.findall(atom+'entry')
    else:raise ValueError('Unsupported feed format')
    if len(entries)>1000:raise ValueError('Feed has too many items')
    seen=set();rows=[]
    for entry in entries:
        is_atom=entry.tag==atom+'entry'
        def field(name):return entry.findtext((atom if is_atom else '')+name) or ''
        title=clean_text(field('title'))
        if not 1<=len(title)<=200:continue
        if is_atom:
            url=next((link.get('href','') for link in entry.findall(atom+'link') if link.get('rel','alternate')=='alternate'),'')
            desc=field('summary') or field('content')
        else:url=field('link');desc=field('description')
        try:
            u=validate_url(url.strip(),hosts)
            # Preserve query: it may identify an actual opportunity, not only marketing.
            url=urlunsplit(('https',u.hostname,u.path or '/',u.query,''))
            if len(url)>1000 or url in seen:continue
        except (ValueError,TypeError):continue
        evidence=clean_text(desc)[:3900]
        kind=classify(title) or classify(title+' '+evidence)
        if not kind or (not evidence and not allow_title_only):continue
        if not evidence:evidence='Unverified feed title; official-page verification required.'
        seen.add(url)
        rows.append(dict(title=title,source_url=url,evidence=evidence,category=kind,deadline=None))
    return rows

def fetch_feed(url,hosts,*,classify=category,scope=None,allow_title_only=False):
    from .shared_source055n import retrieve
    return parse_feed(retrieve(url,hosts,'feed',scope=scope),hosts,classify=classify,allow_title_only=allow_title_only)
