"""Conservative notice parsing: only explicit ISO date/time and unambiguous categories.
Suggestions are never automatically persisted into personal academic records.
"""
import re
from datetime import datetime,timezone,timedelta

PATTERNS={'assignment':r'\b(?:assignment|coursework|submission)\b','test':r'\b(?:test|quiz|continuous assessment)\b','exam':r'\b(?:exam|examination)\b','lecture':r'\b(?:lecture|class|timetable)\b'}
def suggest(title,body):
    if not isinstance(title,str) or not isinstance(body,str) or len(title)>200 or len(body)>4000:raise ValueError('Invalid notice text')
    text=title+'\n'+body
    kinds=[k for k,pattern in PATTERNS.items() if re.search(pattern,text,re.I)]
    # Only a single explicitly labelled calendar instant is suggested. A start
    # is not a deadline for an assignment; a one-off lecture is not recurrence.
    dates=re.findall(r'(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)',text)
    stamp=r'(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})(?![\d:])\s+WAT\b'
    deadlines=re.findall(r'\b(?:deadline|due(?: at| on)?|submit by)\s*[:=-]?\s*'+stamp,text,re.I)
    starts=re.findall(r'\b(?:starts? at|begins? at|scheduled for)\s*[:=-]?\s*'+stamp,text,re.I)
    def instant(values):
        if len(dates)!=1 or len(values)!=1:return None
        try:return datetime.fromisoformat('T'.join(values[0])).replace(tzinfo=timezone(timedelta(hours=1))).isoformat()
        except ValueError:return None
    review_only=bool(re.search(r'\b(?:cancel(?:led|ed|lation)?|postpone(?:d|ment)?|reschedul(?:e|ed|ing)|changed|not due|correction|withdrawn|suspended|no longer|instead of|not scheduled|not starting|do not attend|will not hold)\b',text,re.I))
    ambiguous=bool(re.search(r'\b(?:tomorrow|today|next week|yesterday|tentative|provisional|maybe|to be confirmed|TBC|TBD)\b',text,re.I)) or len(dates)>1 or len(kinds)>1
    # Multiple unlabelled times, another explicit timezone or a range are ambiguous.
    times=re.findall(r'(?<!\d)\d{1,2}:\d{2}(?!\d)',text)
    if len(times)>1 or re.search(r'\b(?:UTC|GMT|WET|CET|EST|PST)\b',text,re.I):ambiguous=True
    kind=kinds[0] if len(kinds)==1 and not review_only else None
    due=instant(deadlines) if kind in ('assignment','test','exam') and not ambiguous and not review_only else None
    start=instant(starts) if kind in ('test','exam','lecture') and not ambiguous and not review_only else None
    # For tests/exams use an explicitly stated start as a planner reminder, not as an official deadline.
    codes={re.sub(r'\s+','',x).upper() for x in re.findall(r'\bcourse(?: code)?\s*[:=-]\s*([A-Za-z]{2,8}\s*\d{2,4}[A-Za-z]?)\b',text,re.I)}
    if len(codes)>1:due=start=None
    return {'suggested_kind':kind,'suggested_deadline':due,'suggested_start':start,'suggested_course_code':next(iter(codes)) if len(codes)==1 and not review_only else None,'requires_student_confirmation':True,'review_only':review_only,'ambiguous':ambiguous or len(codes)>1}

def institutional_category(title):
    if not isinstance(title,str):return None
    if re.search(r'\b(?:academic calendar|registration|matriculation|orientation|examination|exam|timetable|lecture|assignment|resumption|semester|student notice|student circular)\b',title,re.I):return 'institutional_notice'
    return None


def revision(*, notice_id,title,body,course_id,university_id,unit_id,faculty,level,expires_at):
    """Content and audience binding for a preview, not an authorization token."""
    import hashlib,json
    return hashlib.sha256(json.dumps([notice_id,title,body,course_id,university_id,unit_id,faculty,level,expires_at],ensure_ascii=True,separators=(',',':')).encode()).hexdigest()


def material_projection(circle_id,post_id,body):
    """Bounded opaque peer text. Never execute markup or resolve external links."""
    import hashlib,json
    if any(type(x) is not int or not 0<x<2**63 for x in (circle_id,post_id)) or type(body) is not str or not 1<=len(body.strip())<=2000 or len(body)>2000 or any(ord(c)<32 and c not in '\r\n\t' for c in body):raise ValueError('Invalid peer material')
    digest=hashlib.sha256(json.dumps([circle_id,post_id,body],ensure_ascii=True,separators=(',',':')).encode()).hexdigest()
    return {'circle_id':circle_id,'post_id':post_id,'text':body,'revision':digest,'requires_student_confirmation':True,'verified_academic_evidence':False}
