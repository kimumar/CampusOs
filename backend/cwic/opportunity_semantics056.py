"""Explicit, auditable opportunity semantics; broader wording without invented eligibility."""
import re,unicodedata
from datetime import datetime,timezone,timedelta
MONTHS={name:i for i,name in enumerate(('january','february','march','april','may','june','july','august','september','october','november','december'),1)}
MONTHS.update({k[:3]:v for k,v in list(MONTHS.items())});MONTHS['sept']=9
MONTH='|'.join(sorted(MONTHS,key=len,reverse=True))
LABEL=r'(?:application(?:s)? (?:deadline|close(?:s)?(?: on)?|due(?: date)?|end(?:s)?(?: on)?)|deadline(?: for applications)?|closing date|apply (?:by|before|on or before)|submit (?:your )?applications? by|last date to apply|last day to apply|applications? (?:must be |should be )?submitted by|registration deadline)'
RESTRICTION=r'\b(?:not eligible|ineligible|not open|cannot apply|may not apply|except|excluding|excludes?|unless|only if|subject to|conditional|restricted to|not accepting|not available to|must be (?:a )?residents?|must (?:be based|live|reside) (?:in|within)|citizenship requirement|residency requirement|eligibility exceptions|other eligibility criteria|eligible countries)\b'
ELIGIBLE=r'\b(?:open to|eligible|may apply|can apply|welcome(?:d)?|encouraged to apply|invited to apply|accepted|accepting applications from|applications? (?:are )?invited from|applications? (?:are )?open to|available to)\b'
AUDIENCE=r'\b(?:undergraduates?|university students?|college students?|postgraduates?|graduate students?|recent graduates?|early[- ]career (?:researchers?|professionals?|academics?)|students?|bachelor.s|master.s|doctoral|ph\.?d\.? students?|young (?:researchers?|innovators?|entrepreneurs?|professionals?|leaders?)|youth leaders?|student founders?|student innovators?|student[- ]led teams?|undergraduate founders?|tertiary (?:students?|education)|higher education students?|university graduates?|school leavers?|academic researchers?|students? currently enrolled|currently enrolled (?:undergraduate|graduate|postgraduate|university|college|tertiary) students?|currently enrolled students?|research scholars?)\b'
GEOGRAPHY=r'\b(?:nigeria(?:n(?:s| citizens| students| applicants| nationals| residents)?)?|nigeria[- ]based (?:students?|applicants?|researchers?|founders?)|residents? of nigeria|applicants? residing in nigeria|students? based in nigeria|(?:all|any) (?:nationalities|countries)|(?:all|any) african (?:countries|nationalities)|african (?:citizens|students|applicants|nationals|graduates|researchers|residents)|citizens of (?:africa|nigeria|all african countries|any african country)|(?:students|applicants|candidates|graduates) from (?:all african countries|any african country|all countries|any country)|students (?:in|from|across) (?:nigeria|africa|sub[- ]saharan africa|west africa)|(?:applicants?|candidates?|students?|graduates?) from (?:africa|sub[- ]saharan africa|west africa|around the world|anywhere in the world|all over the world|every country)|(?:worldwide|global) (?:applicants?|applications?|eligibility)|no nationality restrictions?|open worldwide|open globally)\b'
# "International students" alone is not all nationalities. Specific restrictive phrases win.
GEO_LIMIT=r'\b(?:only|exclusively|limited to|must (?:reside|live|hold citizenship|be (?:a )?residents?|be based)|citizenship|residency|nationality requirement)\b'
FEE=r'\b(?:application|registration|processing|recruitment) fee (?:is |will be )?(?:required|payable|mandatory)|\b(?:pay|payment of) (?:an? |the )?(?:application|registration|processing) fee\b'
CLOSED=r'\b(?:applications? (?:are |is )?(?:closed|not open)|application window closed|no longer accepting applications|deadline (?:has )?passed|applications? (?:will )?open (?:on|in)\b|applications? (?:have )?ended|not open to Nigerians?|Nigerian (?:applicants|students) (?:are |is )?not eligible)\b'

# Additional explicit wording; ambiguous dates/contradictory restrictions still hold.
LABEL = r'(?:apply no later than|applications? (?:must reach us|must be received|must arrive) by|closing date for applications|application closing date|last date for submission|last date for applications)|'+LABEL
# Keep the full alternation grouped when used with the deadline capture.
LABEL = '(?:'+LABEL+')'
GEOGRAPHY += r'|\b(?:nigerian nationals?|applicants? of any nationality|candidates? of any nationality|students? from all over africa|applicants? from all over africa|citizens of any country)\b'
ELIGIBLE += r'|\b(?:are welcome to apply|may submit applications|are invited to submit applications|applications? (?:are )?(?:accepted|invited) from|residents? of (?:nigeria|africa) may apply)\b'

def norm(text):return ' '.join(unicodedata.normalize('NFKC',text).replace('–','-').replace('—','-').split())

def eligibility(lines):
    hits=[]
    # A label followed by an exact audience/geography value is explicit evidence.
    # Preserve every original line for contradiction checking, and never join arbitrary prose.
    expanded=list(lines);joined_headings=set()
    for i,line in enumerate(lines[:-1]):
        if re.fullmatch(r'(?:eligibility|eligible applicants|who can apply|who is eligible|eligible nationalities|eligible countries)\s*[:?]?',norm(line),re.I):
            value=norm(lines[i+1])
            if re.fullmatch(r'(?:nigerian|african) (?:students|citizens|nationals|applicants|graduates|residents|undergraduates|researchers)(?: only)?\.?|(?:all|any) (?:nationalities|countries|african countries)\.?|nigeria\.?',value,re.I):
                expanded.append('Eligible: '+value);joined_headings.add(i)
    for i,line in enumerate(expanded):
        if i in joined_headings:continue
        if len(line)>400:
            if re.search(RESTRICTION,line,re.I) or re.search(GEO_LIMIT,line,re.I):return []
            continue
        # Never accept conditional or contradictory country wording, even in a separate bullet.
        if re.search(RESTRICTION,line,re.I) and re.search(r'\b(?:nigeria|nigerian|africa|african|nationalit\w*|countries|citizens|residen\w*|eligib\w*|applicants?)\b',line,re.I):return []
        if re.search(GEO_LIMIT,line,re.I) and re.search(r'\b(?:citizens?|countries|nationalit\w*|residen\w*|applicants?|nigeria|nigerian|africa|african)\b',line,re.I):
            # Accept explicit Nigeria-only/Africa-only scopes; reject mixed restrictions.
            if not re.fullmatch(r'(?:open to |eligible: |applications (?:are )?open to )?(?:nigerian|african) (?:students|citizens|nationals|applicants|graduates|residents|undergraduates|researchers) only|residents? of (?:nigeria|africa) only\.?',line,re.I):return []
            hits.append(line);continue
        if re.search(GEOGRAPHY,line,re.I) and (re.search(ELIGIBLE,line,re.I) or re.fullmatch(r'(?:open worldwide|open globally|no nationality restrictions?)\.?',line,re.I)) and not re.search(RESTRICTION,line,re.I) and not re.search(r'\b(?:may be|might be|previously|example|in the past|not|no longer)\b',line,re.I):hits.append(line)
    return hits

def deadlines(lines):
    """Return (UTC cutoff, exact original excerpt) pairs and ambiguity indicator.
    Date-only values use start of stated day in UTC+14 (earliest global civil day),
    explicitly labeled as conservative; no numeric day/month guessing or implied timezone.
    """
    results=[];ambiguous=False
    # Tables and heading/value layouts often split the explicit label and its
    # date into two lines. Rejoin only exact labels followed by one date-shaped
    # value; any unsupported value is still rejected by the original parser.
    combined=[];i=0
    while i<len(lines):
        line=lines[i]
        if i+1<len(lines) and re.fullmatch(LABEL+r'\s*[:\-]?',norm(line),re.I):
            tail=norm(lines[i+1])
            if re.match(r'(?:\d{1,4}[-/ ]|(?:'+MONTH+r')\.?\s+\d)',tail,re.I):
                combined.append(line+' '+lines[i+1]);i+=2;continue
        combined.append(line);i+=1
    for line in combined:
        if len(line)>400:continue
        m=re.search(r'\b'+LABEL+r'\s*[:\-]?\s*(.+)$',norm(line),re.I)
        if not m:continue
        tail=m[1].strip().rstrip('.')
        if re.search(r'\b(?:rolling|until filled|to be announced|TBA|extended|tentative|subject to change)\b',tail,re.I):ambiguous=True;continue
        iso=re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})',tail,re.I)
        try:
            if iso:
                results.append((datetime.fromisoformat(tail.replace('Z','+00:00')),line[:200]));continue
            if re.fullmatch(r'\d{4}-\d{2}-\d{2}',tail):d=datetime.strptime(tail,'%Y-%m-%d')
            else:
                a=re.fullmatch(r'(\d{1,2})(?:st|nd|rd|th)?\s+('+MONTH+r')\.?\s*,?\s+(\d{4})',tail,re.I)
                b=re.fullmatch(r'('+MONTH+r')\.?\s+(\d{1,2})(?:st|nd|rd|th)?\s*,?\s+(\d{4})',tail,re.I)
                if a:d=datetime(int(a[3]),MONTHS[a[2].lower()],int(a[1]))
                elif b:d=datetime(int(b[3]),MONTHS[b[1].lower()],int(b[2]))
                else:ambiguous=True;continue
            cutoff=d.replace(tzinfo=timezone.utc)-timedelta(hours=14)
            results.append((cutoff,(line[:140]+' [date only; conservative early cutoff]')[:200]))
        except (ValueError,OverflowError):ambiguous=True
    return results,ambiguous


def rolling_excerpt(lines):
    """Explicit currently open rolling intake only, never an inferred no-deadline listing."""
    matches=[line for line in lines if len(line)<=200 and re.fullmatch(r'(?:applications (?:are )?(?:open|accepted) (?:on a rolling basis|year[- ]round)|applications (?:are )?(?:open|accepted) until filled|rolling applications (?:are )?(?:open|accepted))\.?',line,re.I)]
    return matches[0] if matches else ''

def fee_text(text):
    # Remove only unambiguous no-fee wording, not a separate fee demand.
    return re.sub(r'\b(?:no (?:application|registration|processing|recruitment) fees? (?:is |are )?(?:required|payable|charged)|(?:application|registration|processing|recruitment) fees? (?:is |are )?not required|no fees? to apply)\b','',text,flags=re.I)
