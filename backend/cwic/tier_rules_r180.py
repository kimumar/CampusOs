"""Tier policy for academic assistance, not a new entitlement authority."""
import re
import unicodedata

FREE_PRACTICE_MAX = 3
PLUS_PRACTICE_MAX = 20
BASIC = frozenset({'recall', 'definition', 'elementary_mcq'})
ADVANCED = BASIC | {'theory', 'calculation', 'application', 'adaptive'}

def practice_limit(question, *, plus):
    """A requested count is a maximum, never a promise of model output."""
    if not plus:return FREE_PRACTICE_MAX
    if isinstance(question,str):
        m=re.search(r'\b(\d{1,3})\s+(?:practice\s+)?(?:questions?|mcqs?|flashcards?|problems?|items?)\b',question,re.I)
        if m:return max(1,min(PLUS_PRACTICE_MAX,int(m[1])))
    return 5


def practice_calculation(question,answer):
    """Check the complete displayed question, not a separately supplied model formula.
    None means unsupported/open; a mismatch or undefined calculation is not a key.
    """
    from .academic_compute_r188 import checkable_calculation,question_verification,ComputeError
    q=question.rstrip('?').strip()
    try:
        r=checkable_calculation(q)
    except (ValueError,ArithmeticError,TypeError,RecursionError):return False
    if r is None:return None
    if r.get('status')!='ok':return False
    if r.get('kind')=='roots':
        # Complete real root set for supported explicit polynomials, rechecked
        # in the original equation. Partial keys are not accepted.
        from .academic_compute_r188 import _SIGNED_LITERAL,_close_claim,_advanced_normal
        eq=re.fullmatch(r'solve\s+(.+?=.+)',_advanced_normal(q),re.I)
        if not eq:return False
        parts=[v.strip() for v in answer.split(',')]
        if len(parts)!=len(r['values']) or any(not _SIGNED_LITERAL.fullmatch(v) for v in parts):return False
        values=sorted(float(v) for v in parts)
        return all(_close_claim(x,y) and question_verification('verify root x='+str(x)+' in '+eq[1],plus=True)['status']=='match' for x,y in zip(values,r['values']))
    if 'value' not in r:return False
    return question_verification('verify '+q+'; result: '+answer,plus=True).get('status')=='match'


def practice_items(raw, *, plus, question=None, validate_keys=False):
    if type(plus) is not bool or type(raw) is not list or not 1 <= len(raw) <= (practice_limit(question,plus=plus) if validate_keys else PLUS_PRACTICE_MAX if plus else FREE_PRACTICE_MAX):
        raise ValueError('Practice question count exceeds tier limit')
    result=[];seen=set()
    for item in raw:
        # Compact tuples reduce output tokens for larger batches. Normalize to
        # the existing client envelope before any validation or presentation.
        if validate_keys and type(item) is list and len(item) in (3,4):
            item=dict(zip(('kind','question','answer','options'),item))
            item.setdefault('options',[])
        if type(item) is not dict or set(item) != {'kind','question','answer','options'} or type(item['kind']) is not str or item['kind'] not in (ADVANCED if plus else BASIC):
            raise ValueError('Practice difficulty not available under this tier')
        q,a,o=item['question'],item['answer'],item['options']
        for text,cap in ((q,300 if plus else 160),(a,1200 if plus else 100)):
            if type(text) is not str or not 1 <= len(text.strip()) <= cap or any(unicodedata.category(c) in ('Cc','Cf','Cs') for c in text):
                raise ValueError('Invalid practice text')
        if type(o) is not list or len(o)>4 or any(type(x) is not str or not 1<=len(x.strip())<=100 or any(unicodedata.category(c) in ('Cc','Cf','Cs') for c in x) for x in o):
            raise ValueError('Invalid options')
        if item['kind']=='elementary_mcq':
            if len(o)<2 or len({x.casefold().strip() for x in o})!=len(o) or a not in o:raise ValueError('Invalid MCQ answer')
        elif o:raise ValueError('Unexpected options')
        if not plus and re.search(r'\b(prove|derive|evaluate|analyse|analyze|justify|design|calculate|compare|critique|discuss|multi[- ]step)\b',q,re.I):
            raise ValueError('Advanced practice requires Plus')
        if validate_keys:
            norm=lambda v:' '.join(unicodedata.normalize('NFKC',v).casefold().split()).rstrip('?.!')
            key=norm(q)
            if key in seen or key==norm(a) or not re.search(r'[\w\d]',key):raise ValueError('Duplicate, circular or empty practice question')
            seen.add(key)
            if re.search(r'\b(?:as shown above|see (?:the )?(?:attached|following) (?:figure|diagram|table)|refer to (?:the )?(?:image|figure|diagram)|(?:data|information) (?:not provided|missing))\b',q,re.I):raise ValueError('Question requires missing context')
            if re.fullmatch(r'(?:unknown|cannot (?:be )?(?:determine|solve)d?|not enough information|insufficient (?:data|information)|undefined|n/?a|ambiguous)[.!]?',a.strip(),re.I):raise ValueError('Unusable answer key')
            checked=practice_calculation(q,a)
            if checked is False or (item['kind']=='calculation' or re.match(r'^(?:calculate|compute|solve|evaluate|differentiate|integrate|find the numerical value)\b',q,re.I)) and checked is not True:raise ValueError('Unverifiable or contradictory calculation key')
            if not plus and checked is not None:raise ValueError('Free generated practice is limited to elementary recall')
            if checked is True:
                # Objective numerical questions use the existing calculation
                # kind. Relabelled advanced questions cannot bypass Free limits.
                if o:raise ValueError('Numerical practice requires an explicit answer')
                item={**item,'kind':'calculation'}
        result.append({'kind':item['kind'],'question':q.strip(),'answer':a.strip(),'options':list(o)})
    return result


def restrict_free_grounded(result, mode):
    """The existing grounded generator returns only one short practice question.
    Reject advanced-looking output; this is not a semantic quality guarantee.
    """
    if mode not in ('explain','practice') or type(result) is not dict:
        raise ValueError('Invalid Free grounded response')
    answer=result.get('answer')
    if type(answer) is not str or not 1<=len(answer.strip())<=600:
        raise ValueError('Free explanation exceeds introductory response limit')
    if mode == 'practice' and result.get('context_clarification') is not True:
        practice_items([{'kind':'recall','question':result['practice_question'],'answer':result['answer'],'options':[]}],plus=False)
    return result
