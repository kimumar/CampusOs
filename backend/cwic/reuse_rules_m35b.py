"""Stateless, short-lived receipt for checked practice with optional course witness.

Only the device retains the draft. The server signs a digest, never a prompt,
answer or document; receipt validation does not acquire an inference lease.
Dynamic academic records and assessments are not cached. Complete, independently
checked source extracts may be reused only with the same consented excerpt.
"""
import hashlib
import hmac
import json
import re
from .ai_quota_rules_m25b import require_request_id

TTL = 300
VERSION = 'm50c3'
HEX = re.compile(r'[0-9a-f]{64}\Z')
# Conservative exclusions: the existing typed router handles live/owned facts.
# A missing or ambiguous source witness is not evidence that it is public.
_DYNAMIC = re.compile(r'\b(?:my|mine|our|today|tomorrow|yesterday|current|latest|recent|now|this week|this month|this year|schedule|timetable|deadline|grade|grades|cgpa|gpa|personal|account|password|address|phone|email|course)\b|\b\d{7,}\b|@', re.I)


def canonical(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode('ascii')
    if len(raw)>32768:raise ValueError('Reuse material exceeds bound')
    return raw


def split_receipt(data):
    if type(data) is not dict:raise ValueError('Invalid generation request')
    if 'reuse_receipt' not in data:return data,None
    token=data['reuse_receipt']
    if type(token) is not str or not 1<=len(token)<=260:raise ValueError('Invalid study receipt')
    return {k:v for k,v in data.items() if k!='reuse_receipt'},token


def source_binding(question, context, witness):
    from .course_context_r183 import requested_code, checked_context
    code=requested_code(question)
    if code is None:
        if context is not None or witness is not None:raise ValueError('Unexpected source context')
        return None
    if context is None or type(witness) not in (tuple,list) or len(witness)!=3:
        raise ValueError('Current authorized course revision required')
    label=checked_context(context)
    if label['code'].replace(' ','')!=code.replace(' ','') or type(witness[0]) is not str or not 1<=len(witness[0])<=128 or type(witness[1]) is not int or witness[1]<1 or type(witness[2]) is not str or not HEX.fullmatch(witness[2]):
        raise ValueError('Invalid course revision witness')
    return [label,list(witness)]


def eligible_source_request(data,context=None,witness=None):
    # A receipt proves only the exact supplied extract, never its publication
    # currency or the ownership of a device-only file. The device must recheck
    # its vault and course witness before sending and publishing a reuse.
    if not (type(data) is dict and set(data)=={'excerpt','question','mode','consent'} and data['consent'] is True and data['mode']=='explain' and type(data['excerpt']) is str and 40<=len(data['excerpt'])<=2400 and data['excerpt']==data['excerpt'].strip() and type(data['question']) is str and 1<=len(data['question'].strip())<=300):return False
    try:
        source_binding(data['question'],context,witness)
        from .grounded_draft_r130 import prepared_reference
        prepared_reference(data['excerpt'],data['question'])
        return True
    except (ValueError,TypeError,KeyError):return False


def eligible_source_result(result,data):
    if type(result) is not dict or set(result)!={'answer','evidence','practice_question','generated','verified','source_sha256','evidence_start'}:return False
    excerpt=data.get('excerpt') if type(data) is dict else None
    evidence=result['evidence'];offset=result['evidence_start']
    if not (type(excerpt) is str and type(evidence) is str and 12<=len(evidence)<=500 and result['answer']==evidence and result['practice_question']=='' and result['generated'] is True and result['verified'] is False and type(offset) is int and offset>=0 and excerpt[offset:offset+len(evidence)]==evidence and result['source_sha256']==hashlib.sha256(excerpt.encode('utf-8')).hexdigest()):return False
    try:
        from .grounded_draft_r130 import constrain_draft
        return constrain_draft(result,excerpt,data['question'],'explain')==result and len(canonical(result))<=12000
    except (ValueError,TypeError,KeyError,OverflowError):return False


def eligible_request(data,context=None,witness=None,progression=None):
    if progression is None and eligible_source_request(data,context,witness):return True
    if not (type(data) is dict and set(data)=={'excerpt','question','mode','consent'} and data['excerpt']==''
            and data['consent'] is True and data['mode'] in ('practice','auto')
            and type(data['question']) is str and 0<len(data['question'].strip())<=300
            and re.search(r'\b(?:practice|questions?|problems?|exercises?)\b',data['question'],re.I)
            and re.search(r'\b(?:arithmetic|numeric|numerical|calculations?|addition|subtraction|multiplication|division|algebra|equations?|polynomials?|calculus|differentiation|integration|trigonometry)\b',data['question'],re.I)
            and progression is None):return False
    try:
        from .generation_safety_r128 import screen
        screen(data['question'])
        source=source_binding(data['question'],context,witness)
        question=data['question']
        if source is not None:
            from .course_context_r183 import _REF
            question=_REF.sub('',question)
        return not _DYNAMIC.search(question)
    except (TypeError,ValueError,KeyError):return False


def canonical_request(data):
    # Only whitespace-equivalent simple questions are normalized. Do not case-fold
    # scientific notation, quoted text, or mathematical identifiers.
    q=data['question']
    if re.fullmatch(r'[A-Za-z][A-Za-z0-9 ?.,\-]{0,299}',q.strip()):
        q=' '.join(q.split())
    return {**data,'question':q}


def eligible_result(result, question=None, *, data=None):
    if data is not None and data.get('excerpt'):
        return eligible_source_result(result,data)
    if type(result) is not dict or not {'answer','practice_question','evidence','source_sha256','source_kind','verified','generated'}<=set(result)<= {'answer','practice_question','evidence','source_sha256','source_kind','verified','generated','practice_items'}:return False
    if not (result['generated'] is True and result['verified'] is False and result['source_kind']=='general_knowledge'
            and result['source_sha256'] is None and result['evidence']=='' and type(result['answer']) is str
            and 0<len(result['answer'])<=3600 and type(result['practice_question']) is str and len(result['practice_question'])<=300):return False
    try:
        from .generation_safety_r128 import screen
        screen(result['answer'],result['practice_question'])
        items=result.get('practice_items')
        if type(items) is not list or not 1<=len(items)<=20:return False
        from .tier_rules_r180 import practice_items
        checked=practice_items(items,plus=True,question=question if question is not None else "20 practice questions",validate_keys=True)
        if checked!=items or any(item['kind']!='calculation' for item in checked):return False
        expected='\n'.join(f"{i}. {item['question']}\nChecked computation: {item['answer']}" for i,item in enumerate(checked,1))
        # No unverified explanatory prose, draft keys or citations are reusable.
        return (result['answer']==expected and result['practice_question']==checked[0]['question']
                and len(canonical(result))<=12000)
    except (TypeError,ValueError,OverflowError):return False


def _mac(secret, binding, fields):
    if type(secret) is not str or len(secret)<16:raise ValueError('Study receipt signing unavailable')
    return hmac.new(secret.encode(),canonical([VERSION,binding,fields]),hashlib.sha256).hexdigest()


def binding(account,epoch,origin,lane,policy,data,capacity_revision=0,*,context=None,witness=None,privacy_revision=0):
    if lane!='paid_academic' or not eligible_request(data,context,witness):raise ValueError('Study receipt not applicable')
    if not isinstance(account,str) or not account or len(account)>128 or not isinstance(epoch,str) or not epoch or len(epoch)>128:raise ValueError('Invalid study authority')
    # Full accepted policy and exact payload; no trimming or semantic similarity.
    from .tutor_rules_r181 import TUTOR_CONTRACT_REVISION
    if type(capacity_revision) is not int or capacity_revision<0:raise ValueError('Invalid capacity revision')
    if type(privacy_revision) is not int or privacy_revision<0:raise ValueError('Invalid private deletion revision')
    return [account,epoch,origin,lane,privacy_revision,TUTOR_CONTRACT_REVISION,capacity_revision,hashlib.sha256(canonical(policy)).hexdigest(),hashlib.sha256(canonical(canonical_request(data))).hexdigest(),hashlib.sha256(canonical(source_binding(data["question"],context,witness))).hexdigest()]


def issue(secret,bound,request_id,result,now,*,data=None):
    if not eligible_result(result,data=data):return None
    request_id=require_request_id(request_id)
    if type(now) is not int or now<0:raise ValueError('Invalid receipt clock')
    fields=[str(now+TTL),request_id,request_id,hashlib.sha256(canonical(result)).hexdigest()]
    return '.'.join([VERSION,*fields,_mac(secret,bound,fields)])


def verify(secret,bound,token,now):
    if type(token) is not str or len(token)>260 or type(now) is not int or now<0:raise ValueError('Invalid study receipt')
    parts=token.split('.')
    if len(parts)!=6 or parts[0]!=VERSION:raise ValueError('Invalid study receipt')
    expiry,original,last,digest,signature=parts[1:]
    if not expiry.isascii() or not expiry.isdecimal() or len(expiry)>12 or not now<int(expiry)<=now+TTL or str(int(expiry))!=expiry:raise ValueError('Expired study receipt')
    require_request_id(original);require_request_id(last)
    if not HEX.fullmatch(digest) or not HEX.fullmatch(signature) or not hmac.compare_digest(_mac(secret,bound,parts[1:-1]),signature):raise ValueError('Study receipt does not match current request')
    return (expiry,original,last,digest)


def renew(secret,bound,verified,request_id):
    expiry,original,_,digest=verified
    fields=[expiry,original,require_request_id(request_id),digest]
    # Absolute expiry is never extended by replay.
    return '.'.join([VERSION,*fields,_mac(secret,bound,fields)])
