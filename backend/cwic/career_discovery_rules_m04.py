"""Bounded discovery-only search and pagination helpers. No permission implied."""
from html.parser import HTMLParser
from urllib.parse import urlsplit,urlunsplit,urljoin,parse_qsl
import re
from .source_fetch051 import validate_url,MAX_BYTES
from .discovery053 import category
from .publisher_directory_rules056 import host_name

# Complement the existing Gigs 24/day, 744/31 days with 8/day, 248/31 days.
DAILY_LIMIT=8
ROLLING_LIMIT=248
ORIGIN='https://api.tavily.com/search'
OPPORTUNITY_QUERIES=(
 'Nigeria undergraduate scholarship bursary financial aid application official',
 'Africa Nigerian students fully funded postgraduate scholarship masters PhD official application',
 'Nigeria African students research grant research placement studentship summer research application',
 'Nigeria students fellowship early career leadership academy training open applications',
 'Africa student innovation competition hackathon design contest entrepreneurship accelerator applications',
 'Nigeria international student exchange academic mobility summer school funded application',
 'African university student conference research symposium travel grant call for papers',
 'Nigeria undergraduate professional training certification student skills academy applications',
 'West Africa student startup funding youth enterprise grant competition open application',
 'Nigeria female students STEM scholarship engineering technology grant official application',
 'Africa graduate research fellowship agriculture health engineering social sciences applications',
 'Nigerian students disability inclusion education funding scholarship application official',
 'Nigeria undergraduate scholarship oil gas foundation corporate social responsibility applications',
 'Nigeria state government scholarship bursary tertiary institutions application official',
 'Nigeria university students foundation education support financial aid application',
 'African students fully funded summer institute winter school leadership training application',
 'Nigeria undergraduate STEM engineering design challenge research internship application',
 'African medical health science students research fellowship training grants application',
 'Nigeria law humanities social sciences students essay competition debate moot court application',
 'Nigeria undergraduate student startup incubator pitch competition grant open call',
 'African youth climate sustainability agriculture energy innovation challenge funding',
 'Nigeria students free professional certification digital skills training application',
 'International students Nigeria funded academic exchange visiting undergraduate application',
 'African students conference travel bursary abstract submission academic symposium',
 'Nigeria students women in technology education scholarship mentoring programme',
 'African youth entrepreneurship social impact fellowship open call application',
 'Nigeria students open call youth leadership volunteering funded training programme',
 'African university students postgraduate research assistantship doctoral studentship funding',
)

JOB_QUERIES=(
 'Nigeria Lagos Abuja entry level graduate trainee internship official careers jobs greenhouse lever ashby',
 'Nigeria worldwide remote no experience junior customer support virtual assistant official careers ATS',
 'Nigeria Africa remote entry level data annotation AI evaluator writing research tutoring official vacancies',
 'Nigeria graduate internship engineering accounting marketing design operations software official careers',
 'Worldwide remote graduate trainee junior entry level job boards smartrecruiters workable recruitee',
 'Nigeria state local part time paid internship apprenticeship training provided employer careers',
)

def plan(index):
    if type(index) is not int or index<0:raise ValueError('Invalid discovery cursor')
    # Owner priority: all additional search calls serve Campus Opportunities.
    # Gigs retains its independent search lane and recognized ATS lead intake.
    return 'opportunities',OPPORTUNITY_QUERIES[index%len(OPPORTUNITY_QUERIES)]

def search_lead(url,title):
    """Only retain a public-shaped HTTPS URL and category-bearing title. No snippets."""
    try:
        if not isinstance(url,str) or len(url)>1000 or not isinstance(title,str):return None
        p=urlsplit(url);host=host_name(p.hostname)
        validate_url(url,{host})
        if p.port not in (None,443) or not p.path.strip('/') or '%' in p.path or '//' in p.path or any(v in ('.','..') for v in p.path.split('/')):return None
        if re.search(r'\.(?:pdf|zip|docx?|xlsx?|png|jpg|exe)$',p.path,re.I):return None
        if p.query:
            allowed={'id','opportunity_id','posting_id','slug','p','utm_source','utm_medium','utm_campaign','utm_content','utm_term','gclid','fbclid'}
            pairs=parse_qsl(p.query,strict_parsing=True,max_num_fields=12)
            if any(k not in allowed or not re.fullmatch(r'[A-Za-z0-9_.~-]{1,160}',v) for k,v in pairs):return None
        from campus_gigs.duplicate_rules055l import canonical_application
        clean=canonical_application(url) or url
        title=' '.join(title.split())[:150]
        if not 12<=len(title)<=150 or not category(title):return None
        return clean,title,host
    except (ValueError,TypeError,AttributeError):return None

class Navigation(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.next=[];self.headings=[];self.h1=False;self.hidden=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ('script','style','template','noscript'):self.hidden+=1
        if self.hidden:return
        if tag=='h1':self.h1=True
        if tag in ('a','link') and 'next' in (a.get('rel') or '').lower().split() and len(self.next)<10:self.next.append(a.get('href') or '')
    def handle_endtag(self,tag):
        if tag in ('script','style','template','noscript'):self.hidden=max(0,self.hidden-1)
        if tag=='h1':self.h1=False
    def handle_data(self,data):
        if self.h1 and not self.hidden and len(self.headings)<30:self.headings.append(data[:300])

def parse(raw):
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:raise ValueError('Invalid page')
    p=Navigation();p.feed(raw.decode('utf-8'));return p

def pagination(raw,base,permitted):
    """Explicit next links only; same scope, forward page number, bounded to 50."""
    b=urlsplit(base);out=[]
    def page(u):
        pairs=parse_qsl(u.query,strict_parsing=True,max_num_fields=12) if u.query else []
        values=[v for k,v in pairs if k=='page']
        if len(values)>1:return None
        if values:
            if not re.fullmatch(r'[1-9]\d?',values[0]):return None
            return u.path, int(values[0])
        m=re.fullmatch(r'(.*?)/page/([1-9]\d?)/?',u.path)
        return (m[1].rstrip('/'),int(m[2])) if m else (u.path.rstrip('/'),1)
    try:old=page(b)
    except ValueError:return []
    if old is None:return []
    for href in parse(raw).next:
        try:
            if not href:continue
            url=urljoin(base,href);u=validate_url(url,{b.hostname});new=page(u)
            if new is None or new[0].rstrip('/')!=old[0].rstrip('/') or not old[1]<new[1]<=50 or not permitted(url):continue
            if url not in out:out.append(url)
        except (ValueError,TypeError):continue
    return out[:3]

def direct_candidate(raw,url):
    # The indexed title is not authoritative; use the actual page heading and
    # still send through the separate eligibility/deadline verification worker.
    title=' '.join(' '.join(parse(raw).headings).split());kind=category(title)
    if not kind or not 12<=len(title)<=200 or re.fullmatch(r'(?:all |current |latest |available |open )?(?:scholarships|opportunities|funding opportunities|student opportunities|fellowships|grants)(?: for students)?',title,re.I):return []
    return [{'title':title,'source_url':url,'category':kind,'deadline':None,'evidence':'Official-page heading candidate; independent eligibility and deadline review required.'}]
