"""Minimal, explicitly requested, account-scoped course context for tutoring.

A synced course label is user metadata, not a verified syllabus. No lecture
notes, grades, identifiers, staff details or other course records reach inference.
"""
import re
from .generation_safety_r128 import screen

# Only an explicit course reference, not an inferred department or broad search.
_REF = re.compile(r'\b(?:for|in|about)\s+(?:my\s+)?course\s+([A-Za-z]{2,8}\s?\d{2,4}[A-Za-z]?)\b', re.I)
_CODE = re.compile(r'[A-Za-z]{2,8}\s?\d{2,4}[A-Za-z]?\Z')
_TITLE = re.compile(r"[\w &.,()/'-]{1,100}\Z", re.UNICODE)

def requested_code(question):
    if not isinstance(question,str) or len(question)>300:return None
    matches=list(_REF.finditer(question))
    if len(matches)!=1:return None
    return matches[0].group(1).upper()

def context_label(code,title):
    if type(code) is not str or not _CODE.fullmatch(code):raise ValueError('Invalid course code')
    if type(title) is not str or not _TITLE.fullmatch(title) or not title.strip():raise ValueError('Invalid course label')
    screen(code,title)
    return {'code':code.upper(),'title':title.strip(),'source':'student_course_label_not_verified_syllabus'}

def load_context(account,question,*,plus):
    """At most two matching owned course rows; duplicates fail closed."""
    code=requested_code(question) if plus is True else None
    if code is None:return None,None
    from accounts.models import StudentUser, AcademicRecord
    from accounts.academic_workspace_r141 import fresh_user
    from .generation_entitlement_r99 import eligible
    user=StudentUser.objects.filter(pk=account,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if user is None or not eligible(user):raise PermissionError('Course access changed')
    user=fresh_user(user,'courses')
    compact=code.replace(' ','')
    spaced=re.sub(r'(?<=[A-Z])(?=\d)',' ',compact,count=1)
    from django.db.models import Q
    rows=list(AcademicRecord.objects.filter(user=user,kind='course',is_deleted=False).filter(Q(payload__code__iexact=compact)|Q(payload__code__iexact=spaced)).order_by('pk')[:2])
    if len(rows)!=1:return None,None
    from accounts.academic_sync_r98 import snapshot
    row=snapshot(rows[0]); p=row.get('payload') or {}
    if row.get('deleted') or row.get('review_required'):return None,None
    try:label=context_label(p.get('code'),p.get('title'))
    except ValueError:return None,None
    # Internal witness never goes to the model or client; no extra persistent row.
    user=fresh_user(user,'courses')
    if not eligible(user):raise PermissionError('Course access changed')
    from .access056 import decisions
    if not decisions(user)['paid_access']:raise PermissionError('Course access changed')
    return label,(row['id'],row['revision'],row['digest'])

def checked_context(value):
    if type(value) is not dict or set(value)!={'code','title','source'}:raise ValueError('Invalid course context')
    if context_label(value['code'],value['title'])!=value:raise ValueError('Invalid course context')
    return dict(value)

# Explicit record lookup only; no programme inference or fuzzy identity joins.
_RECORD_CODE = re.compile(r'\b([A-Za-z]{2,8})\s*(\d{3,4}[A-Za-z]?)\b')
_NAMED_RECORD = re.compile(r'\b(?:for|in|about|of)\s+(?:my\s+)?course\s+([^?!.]{1,100})\s*[?!.]?$', re.I)

def record_selector(question):
    """Return a bounded exact selector, None for a generic list, or ambiguous."""
    if not isinstance(question,str) or not 1<=len(question)<=300:
        raise ValueError('Invalid academic question')
    explicit=list(_REF.finditer(question))
    codes={re.sub(r'\s+','',m.group(1)).upper() for m in explicit}
    codes.update((m.group(1)+m.group(2)).upper() for m in _RECORD_CODE.finditer(question) if m.group(1).lower() not in {'last','past','next','year','for','since','over','within','after','before','from','about','around','time','total'})
    if len(codes)>1:return ('ambiguous','')
    if codes:return ('code',next(iter(codes)))
    named=_NAMED_RECORD.search(question)
    if named:
        title=named.group(1).strip()
        return ('title',title) if title and _TITLE.fullmatch(title) else ('ambiguous','')
    return None
