"""Conservative evidence gate. No paid AI services, no fabricated eligibility."""
import re
from urllib.parse import urlparse
from .department_matching import CAREERS

SENIOR = re.compile(r"\b(senior|staff engineer|principal|director|head of|lead engineer|manager|phd|doctorate|masters degree required|mba required)\b", re.I)
YEARS = re.compile(r"\b(?:[3-9]|[1-9][0-9])\s*(?:\+|(?:-|–|—|to)\s*\d+)?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:relevant\s+|professional\s+|work\s+)?experience\b|\b(?:minimum|at least|over|more than)\s+(?:of\s+)?(?:[3-9]|[1-9][0-9])\s*(?:years?|yrs?)\b", re.I)
YEARS_RANGE = re.compile(r"\b(?:[3-9]|[1-9][0-9])\s*(?:-|–|—|to)\s*\d+\s*(?:years?|yrs?)\b|\b(?:[3-9]|[1-9][0-9])\s*\+\s*(?:years?|yrs?)\b", re.I)
UNPAID = re.compile(r"\b(unpaid|volunteer only|commission only|no compensation|without pay)\b", re.I)
PAID = re.compile(r"\b(paid internship|paid position|paid role|competitive salary|salary range|annual salary|monthly salary|hourly pay|compensated internship|remuneration)\b|(?:₦|\$|USD|NGN|GBP|EUR)\s*[0-9][0-9,]+", re.I)
NIGERIA = re.compile(r"\b(nigeria|nigerian applicants|remote - africa|remote across africa|remote worldwide|work from anywhere|globally remote|worldwide remote)\b", re.I)
EXCLUDES = re.compile(r"\b(nigeria not eligible|excluding nigeria|not available in nigeria|us only|united states only|uk only|europe only|eu only|must reside in (?:the )?(?:us|usa|uk|eu))\b", re.I)
BEGINNER_TITLE = re.compile(r"\b(internship|intern|apprentice|apprenticeship|entry.level|junior|graduate trainee|graduate program|graduate programme|trainee|assistant|associate|coordinator|representative|enumerator|annotator|evaluator|tutor|proofreader|transcriber|copywriter|writer|customer service agent|customer support agent|help desk|data entry|field officer|community facilitator)\b", re.I)
BEGINNER_REQUIREMENTS = re.compile(r"\b(?:no (?:prior )?experience (?:required|needed)|(?:0|1)\s*(?:-|–|to)\s*2\s*(?:years?|yrs?)|0\s*(?:-|–|to)\s*1\s*(?:years?|yrs?)|up to 2 years|fresh graduates? welcome|early career applicants? welcome|undergraduates? (?:may|can|are encouraged to) apply|students? (?:may|can|are encouraged to) apply)\b", re.I)
REMOTE = re.compile(r"\b(remote|work from anywhere|distributed)\b", re.I)
ONSITE = re.compile(r"\b(on.site|on site|in.office|in office|hybrid)\b", re.I)
STATES = ('Abia','Adamawa','Akwa Ibom','Anambra','Bauchi','Bayelsa','Benue','Borno','Cross River','Delta','Ebonyi','Edo','Ekiti','Enugu','Gombe','Imo','Jigawa','Kaduna','Kano','Katsina','Kebbi','Kogi','Kwara','Lagos','Nasarawa','Niger','Ogun','Ondo','Osun','Oyo','Plateau','Rivers','Sokoto','Taraba','Yobe','Zamfara','FCT')
CATEGORIES={
 'economic-research':('economic analyst','economic research','economist assistant'),
 'policy-research':('policy assistant','policy research','public policy'),
 'market-research':('market research','consumer insights','research assistant'),
 'financial-analysis':('financial analyst','financial research'),
 'governance':('governance','civic engagement','public affairs'),
 'ngo-programmes':('programme assistant','program assistant','ngo','development assistant'),
 'social-research':('social research','field enumerator','survey assistant'),
 'communications':('communications','public relations','media assistant'),
 'editing':('editorial','proofreader','copy editor','editor assistant'),
 'writing':('content writer','copywriter','technical writer','writing assistant'),
 'publishing':('publishing','editorial intern'),
 'language-services':('translation','transcription','language annotator'),
 'software':('software developer','backend','frontend','software engineer'),
 'it-support':('it support','technical support','help desk'),
 'data-support':('data assistant','junior data','data annotation','data entry'),
 'software-testing':('qa tester','software testing','test engineer'),
 'laboratory':('laboratory assistant','lab technician','lab intern'),
 'research':('research assistant','research intern'),
 'technical':('technical assistant','technical trainee','technician'),
 'tutoring':('tutor','teaching assistant'),
 'health-programmes':('health programme','health program','public health'),
 'engineering':('engineering intern','graduate engineer','engineering trainee'),
 'quality-control':('quality control','quality assurance'),
 'energy':('solar','renewable energy'),
 'agriculture':('agriculture','agronomy','farm assistant','extension officer'),
 'agribusiness':('agribusiness','agricultural marketing'),
 'environment':('environmental','sustainability'),
 'clinical-support':('clinical assistant','medical assistant'),
 'education':('education assistant','education intern'),
 'curriculum':('curriculum','learning design'),
 'finance':('finance intern','finance assistant'),
 'accounting':('accounting','bookkeeping'),
 'marketing':('marketing assistant','marketing intern'),
 'operations':('operations assistant','operations intern'),
 'arts':('graphic designer','creative assistant','illustrator'),
 'legal':('legal intern','legal research','legal assistant'),
 'compliance':('compliance intern','compliance assistant'),
 'gis':('gis assistant','geospatial'),
 'planning':('urban planning','architecture intern'),
 'hospitality':('hospitality assistant','hotel trainee'),
 'tourism':('tourism assistant','travel intern')
}


# Hard limit: any stated experience range whose upper bound exceeds two years
# is unsuitable for the Campus Gigs feed, including preferred experience.
_NUMBER = r"(?:\d{1,2}|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_NUM_WORDS = {'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12}
_EXPERIENCE = re.compile(
    rf"\b(?P<start>{_NUMBER})\s*(?:\+|(?:-|–|—|to)\s*(?P<end>{_NUMBER}))?\s*(?:years?|yrs?)\b"
    rf"|\b(?:experience|experience\s+of)\s*(?:of\s+)?(?P<reverse>{_NUMBER})\s*(?:years?|yrs?)\b",
    re.I,
)
# Recognize years requirements in qualifications even if many words separate
# 'years' and 'experience': e.g. '3+ years of professional copywriting experience'.
def experience_over_two(description):
    value = re.sub(r'<[^>]+>', ' ', description or '')
    for m in _EXPERIENCE.finditer(value):
        before = value[max(0,m.start()-100):m.start()].lower()
        after = value[m.end():min(len(value),m.end()+120)].lower()
        # Date of employment or company-age statements must not be interpreted as requirements.
        # Restrict year counts to experience/qualification contexts.
        context = before + ' ' + after
        if not re.search(r'\b(experience|experienced|requirements?|qualifications?|background|expertise|professional|industry|practice|working|work|minimum|preferred|mandatory|must have|at least|career)\b',context,re.I):
            continue
        def num(s):
            return _NUM_WORDS.get((s or '').lower(),int(s) if (s or '').isdigit() else 0)
        counts=[num(m.group('start')),num(m.group('end')),num(m.group('reverse'))]
        if max(counts)>2:
            return True
    return False

# Explicit owner exclusions remain blocked even when an upstream feed is stale.
BLOCKED_MONIEPOINT_TITLES = frozenset({
    'copywriter', 'fraud investigation officer', 'engineering relations partner'
})
def owner_blocked(employer, title):
    return (str(employer or '').strip().casefold()=='moniepoint'
            and str(title or '').strip().casefold() in BLOCKED_MONIEPOINT_TITLES)

# Geographic exclusions must override any API-level worldwide/country flags.
# Avoid treating a job's customer markets or languages as hiring restrictions;
# only explicit applicant/residency/work-location limitations are decisive.
_HIRING_REGION_RE = re.compile(
    r"\b(?:"
    r"(?:job\s+)?(?:opening|position|role|vacancy|hiring|applicants?|candidates?|contractors?|workers?|experts?|residents?|talent)"
    r".{0,70}?(?:exclusive(?:ly)?|only|restricted|limited|based|located|residing|from|in|to|must\s+(?:be|live|reside|work))"
    r".{0,55}?(?:filipin(?:o|a)s?|philippines|latam|latin\s+america(?:n)?|caribbean|india\s+only|"
    r"pakistan\s+only|us\s+only|usa\s+only|uk\s+only|canada\s+only|europe\s+only|eu\s+only|apac\s+only)"
    r"|(?:filipin(?:o|a)s?|philippines|latam|latin\s+america(?:n)?|caribbean|india|pakistan|"
    r"united\s+states|usa|uk|canada|europe|eu|apac)"
    r".{0,40}?(?:applicants?|candidates?|residents?|locals?|only|based|exclusive(?:ly)?)"
    r"|(?:location|work\s+location|job\s+location|residency|eligible\s+countries|country\s+restrictions?)\s*[:\-]\s*"
    r"(?:remote\s*[-–]\s*)?(?:latam|latin\s+america|caribbean|philippines|filipin(?:o|a)s?|apac)"
    r")\b", re.I)
_ONLY_COUNTRY_RE = re.compile(
    r"\b(?:only\s+(?:open\s+to|accepting|available\s+to)|exclusively\s+(?:for|to)|restricted\s+to|"
    r"must\s+(?:reside|live|be\s+based|be\s+located)\s+in)\s+"
    r"(?:candidates?\s+|residents?\s+|applicants?\s+)?(?:from\s+|in\s+)?"
    r"(?:the\s+)?(?:philippines|filipin(?:o|a)s?|latam|latin\s+america|caribbean|"
    r"india|pakistan|united\s+states|usa|uk|canada|europe|eu|apac)\b",re.I)
_REGION_LABEL_RE = re.compile(
    r"\b(?:remote|location|region|work\s+from|based)\s*[:\-]\s*"
    r"(?:latam|latin\s+america|caribbean|philippines|filipin(?:o|a)s?|apac)\b", re.I)

def explicitly_excludes_nigeria(description, location=''):
    """Detect explicit foreign-only application restrictions, even on 'worldwide' API jobs."""
    text=' '.join((str(location or ''),re.sub(r'<[^>]+>',' ',str(description or ''))))
    if EXCLUDES.search(text): return True
    # Explicit negation can be separated by HTML/line breaks. A mention of
    # Nigeria is not affirmative evidence when applicants are disallowed.
    if re.search(r'\b(?:nigerian (?:applicants?|candidates?|residents?|students?)|(?:applicants?|candidates?|residents?) (?:in|from) nigeria)\s+(?:(?:are|is)\s+)?(?:not (?:eligible|accepted|welcome|permitted)|(?:cannot|may not) apply)\b|\b(?:not accepting|do not accept|cannot accept) (?:applications?|applicants?|candidates?) (?:in|from) nigeria\b|\b(?:except|excluding|not available in|not open to) nigeria(?:ns?)?\b',' '.join(text.split()),re.I):return True
    if _ONLY_COUNTRY_RE.search(text) or _REGION_LABEL_RE.search(text):return True
    # Take care not to treat a market/technology mention as a restriction.
    if _HIRING_REGION_RE.search(text):return True
    # Country enumerations in an explicit eligible-countries clause excluding Nigeria.
    for m in re.finditer(r'\b(?:selected\s+countries|eligible\s+countries|countries\s+include|available\s+in)\s*[:\-]?\s*([^.!?\n]{12,240})',text,re.I):
        clause=m.group(1).lower()
        if ('nigeria' not in clause and 'worldwide' not in clause and 'africa' not in clause
            and len(re.findall(r',|\band\b',clause))>=2):return True
    return False

# Evidence must refer to eligible applicant geography or working country,
# NOT merely a globally distributed company or international customers.
_WORLDWIDE_HIRING = re.compile(
    r"\b(?:"
    r"(?:open\s+to|accept(?:ing)?|welcome|hire|hiring|recruit(?:ing)?|consider(?:ing)?)"
    r".{0,48}?(?:applicants?|candidates?|people|workers?|talent|individuals?|professionals?)?"
    r".{0,32}?(?:worldwide|globally|from\s+any\s+country|from\s+all\s+countries|anywhere\s+in\s+the\s+world)"
    r"|(?:applicants?|candidates?|people|workers?|talent|individuals?|professionals?)"
    r".{0,36}?(?:welcome|accepted|eligible|may\s+apply|can\s+apply)"
    r".{0,30}?(?:worldwide|globally|from\s+any\s+country|from\s+all\s+countries)"
    r"|(?:applicants?|candidates?|people|workers?|talent)\s+(?:worldwide|globally)\s+(?:are\s+)?(?:welcome|accepted|eligible)"
    r"|(?:work|working|remote\s+work|position|role|job)"
    r".{0,25}?(?:from|in)\s+(?:any\s+country|all\s+countries|anywhere\s+in\s+the\s+world)"
    r"|(?:no\s+country\s+restrictions?|location\s+independent\s+role|open\s+to\s+all\s+countries)"
    r")\b",re.I)

def worldwide_hiring_evidence(description):
    """Explicit worldwide candidate eligibility; never infer from global business scope."""
    clean = re.sub(r'<[^>]*>', ' ',str(description or ''))
    clean = re.sub(r'\s+', ' ',clean)[:30000]
    # Country-only clauses take precedence over all worldwide hints.
    if explicitly_excludes_nigeria(clean):
        return False
    # Reject ambiguous or negated global scope before treating it as affirmative.
    # Conservative false negatives stay in the existing potential/review lane.
    for clause in re.split(r'[.!?;]+', clean):
        if re.search(r'\b(?:worldwide|globally|any country|all countries|anywhere in the world)\b',clause,re.I) and re.search(r'\b(?:not|never|cannot|can.t|don.t|doesn.t|may|might|subject to|except|excluding|restrictions apply)\b',clause,re.I):
            return False
    return bool(_WORLDWIDE_HIRING.search(clean))

def category_slugs(title):
    t=(title or '').lower()
    result={slug for slug, phrases in CATEGORIES.items() if any(p in t for p in phrases)}
    # A broad general feed is fine; department feed requires a substantive match.
    return result or {'general'}

def evaluate(job, reuse_permitted=False):
    """Return (decision, reason, metadata). 'eligible' requires permission for minimal factual job indexing."""
    title=str(job.get('title',''))[:240]; description=str(job.get('description',''))[:10000]
    location=str(job.get('location',''))[:160]; text=' '.join((title,description,location))
    url=str(job.get('application_url',''))
    parsed=urlparse(url)
    if parsed.scheme!='https' or not parsed.hostname: return 'reject','invalid_application_url',{}
    if owner_blocked(job.get('employer'), title): return 'reject','owner_blocked',{}
    if SENIOR.search(title): return 'reject','senior_title',{}
    if experience_over_two(description): return 'reject','experience_over_two_years',{}
    # A preference for experience is not an absolute eligibility requirement.
    # But if a posting demands 3+ years, it must not be marketed to beginners.
    from cwic.opportunity_semantics056 import fee_text
    if re.search(r"\b(application fee|registration fee to apply|pay to apply|recruitment fee)\b", fee_text(text), re.I):
        return 'reject','applicant_fee_or_payment_demand',{}
    if explicitly_excludes_nigeria(description,location): return 'reject','nigeria_excluded',{}
    pay_status='unpaid' if UNPAID.search(text) else ('paid' if PAID.search(text) else 'unconfirmed')
    # Campus Gigs indexes general career vacancies too. Absence of an intern/junior
    # keyword is not disqualifying. Senior roles and mandatory 3+ years are handled
    # above; the source posting remains authoritative for other requirements.
    # Structured employer location first; never infer "remote" from job description perks.
    # Fully remote is required whenever the place of work is outside Nigeria.
    loc=location.lower()
    workplace_type=str(job.get('workplace_type','')).strip().lower()
    remote=workplace_type in {'remote','fully remote'} or bool(re.search(r'\b(remote|work from anywhere|distributed worldwide)\b', loc)) or bool(re.search(r'\b(?:this (?:role|position|job) is (?:fully )?remote|work remotely from nigeria|fully remote role)\b', description, re.I))
    hybrid=workplace_type=='hybrid' or bool(re.search(r'\bhybrid\b', loc)) or bool(re.search(r'\b(?:hybrid work (?:arrangement|schedule)|this (?:role|position|job) is hybrid)\b', description, re.I))
    onsite=workplace_type in {'on-site','onsite','on site','in-office','in office'} or bool(re.search(r'\b(on.site|on site|in.office|in office)\b', loc)) or bool(re.search(r'\b(?:this (?:role|position|job) is (?:on.site|in.office)|work (?:on.site|in.office)|based (?:on.site|in.office) in)\b', description, re.I))
    if hybrid: arrangement='hybrid'
    elif onsite: arrangement='onsite'
    elif remote: arrangement='remote'
    else: return 'hold','work_arrangement_unproven',{}
    state=next((st for st in STATES if re.search(r'(?<![A-Za-z])'+re.escape(st)+r'(?![A-Za-z])',location,re.I)), '')
    nigeria_place=bool(state or re.search(r'\bnigeria\b',loc))
    # Remote eligibility must explicitly permit Nigeria, Africa-wide or worldwide.
    # Bare 'remote' in a foreign location never suffices.
    explicit_remote_eligible=(
        bool(re.search(r'\b(nigeria|worldwide|global|anywhere|africa)\b', loc))
        or bool(re.search(r'\b(?:applicants?|candidates?|workers?|residents?|people|talent)\s+(?:based\s+|located\s+|residing\s+|working\s+)?(?:in|from|across|throughout)\s+nigeria\b',description,re.I))
        or bool(re.search(r'\b(?:nigerian applicants?|nigerian residents?|nigerians? (?:may|can) apply|open to nigeria|eligible in nigeria|remote (?:across|throughout) africa|remote worldwide|work from anywhere|globally remote|worldwide remote|worldwide applicants?)\b',description,re.I))
    )
    if arrangement == 'remote':
        # Second pass: explicit application eligibility in the full posting,
        # rather than a narrow title/location keyword check. Generic claims
        # such as "global company" do NOT prove worldwide hiring rights.
        if not explicit_remote_eligible:
            explicit_remote_eligible = worldwide_hiring_evidence(description)
        if not explicit_remote_eligible or EXCLUDES.search(text): return 'hold','remote_nigeria_eligibility_unproven',{}
    else:
        if not nigeria_place or not state: return 'reject','non_nigerian_onsite_or_hybrid',{}
    # Exclude stale talent pools and non-vacancy applications.
    if re.search(r'\b(not an active job opening|talent community only|general application pool|future opportunities only)\b',description,re.I):
        return 'reject','not_active_vacancy',{}
    if not reuse_permitted: return 'hold','source_indexing_permission_pending',{}
    return 'eligible','evidence_sufficient',{'arrangement':arrangement,'state':state,'categories':category_slugs(title), 'pay_status':pay_status, 'evidence':'Employer listing assessed for work arrangement, country eligibility and stated experience requirements; applicant must verify all qualifications on the original page. Compensation may be unconfirmed'}
