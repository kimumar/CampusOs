"""Nonfinancial outreach events; exact scope, consent and bounded dates."""
from datetime import datetime,timedelta
import hashlib,hmac,re
TEMPLATES={
 'orientation':('Freshers orientation','Introduce Campus Walk, demonstrate account and privacy controls, and explain voluntary membership. No unsolicited messages.'),
 'academic_advocacy':('Academic advocacy','Explain CGPA tracking, study planning and academic recovery tools. No grade guarantees.'),
 'exam_preparation':('Examination preparation','Demonstrate revision, Recall and practice tools outside protected assessments. No grade guarantees.'),
 'outreach':('Campus outreach','Explain existing student services and collect voluntary feedback. No sales or earnings promises.'),
}
CONSENT='I voluntarily record a code-confirmed check-in. This is not proof of physical presence, learning, acquisition, payment or reward. I can remove my check-in; the restricted audit history is retained.'
CONSENT_DIGEST=hashlib.sha256(CONSENT.encode()).hexdigest()

def text(value,limit):
    if not isinstance(value,str) or not 1<=len(value.strip())<=limit or any(ord(c)<32 or ord(c)==127 for c in value) or re.search(r'://|@|\bwww\.',value,re.I):raise ValueError('Bounded plain event text required; no contact details or links')
    return value.strip()

def aware(v):return isinstance(v,datetime) and v.utcoffset() is not None

def proposal(kind,scope,title,venue,start,end,capacity,now,can_campus):
    if kind not in TEMPLATES or scope not in ('campus','department') or (scope=='campus' and can_campus is not True):raise ValueError('Eligible outreach scope required')
    if not all(aware(v) for v in (start,end,now)) or not now<start<=now+timedelta(days=90) or not timedelta(minutes=15)<=end-start<=timedelta(hours=8):raise ValueError('Future event within 90 days and 15 minutes to 8 hours required')
    if type(capacity) is not int or not 1<=capacity<=1000:raise ValueError('Capacity must be 1–1000')
    return text(title,120),text(venue,160)

def transition(state,action,revision,expected,starts,now,eligible):
    if type(expected) is not int or expected!=revision:raise ValueError('Event changed; refresh')
    if action=='approve' and state=='proposed' and eligible is True and now<starts:return 'approved'
    if action=='reject' and state=='proposed':return 'rejected'
    if action=='cancel' and state in ('proposed','approved'):return 'cancelled'
    raise ValueError('Invalid event transition')

def visible(scope,event_university,event_unit,viewer_university,viewer_unit):
    return scope in ('campus','department') and event_university==viewer_university and (scope=='campus' or event_unit==viewer_unit)

def checkin(*,state,start,end,now,eligible,token,provided,consent,accepted,existing,count,capacity):
    if state!='approved' or eligible is not True or not start<=now<end or accepted is not True or consent!=CONSENT_DIGEST or not isinstance(provided,str) or not re.fullmatch(r'[0-9a-f]{32}',provided) or not hmac.compare_digest(token,provided):raise ValueError('Current approved event, exact consent and check-in code required')
    if existing:return 'existing'
    if not 0<=count<capacity:raise ValueError('Event capacity reached')
    return 'record'
