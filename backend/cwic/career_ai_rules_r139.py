"""Pure evidence-only career recovery. Model chooses a verbatim wrapped clause.
No model-generated facts, links, permissions, deadlines, or publication decisions.
"""
import hashlib,json,re
from datetime import datetime
from .generation_safety_r128 import screen

VERSION='r139-v1'
MAX_TEXT=3200
MAX_QUOTE=360
MAX_CONSIDERED=8
MAX_ATTEMPTS=1
# A conservative *reservation* per review, including all three model calls,
# HTTP bounds, moderation, and failure overhead. Never refund unused time.
RESERVE_SECONDS=120
QUIET_SECONDS=120
SLOTS=256
GIG_REASONS=frozenset({'beginner_evidence_missing','remote_nigeria_eligibility_unproven','work_arrangement_unproven'})
OPPORTUNITY_REASONS=frozenset({'Nigeria eligibility not explicitly confirmed','Student or early-career audience not explicit'})
LANES=('gigs','opportunities')
# Only explicit statements, not conditional, quoted, historical or speculative text.
EXPLICIT=re.compile(r'\b(?:no (?:prior |previous |professional |commercial |paid |work )*experience (?:is )?(?:required|necessary|needed)|(?:students|graduates|beginners|entry.level applicants|applicants|candidates) (?:from (?:nigeria|africa|all african countries|all countries|any country) )?(?:are (?:welcome|eligible|invited|encouraged) to apply|may apply)|(?:fully remote|remote worldwide|worldwide applicants welcome)|open (?:to (?:nigerian|african) (?:students|applicants|graduates)|worldwide|globally)|(?:applications? (?:are )?(?:open to|accepted from|invited from)) (?:students|applicants|graduates) (?:from |in )?(?:nigeria|africa|all african countries|all countries))\b',re.I)
QUALIFIER=re.compile(r'\b(?:if|unless|except|however|but|subject to|provided that|may be|might be|example|previously|formerly|not open|not eligible|not welcome|only|exclusively|restricted|limited|must|minimum|requires?)\b',re.I)

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def evidence_text(value):
    # No truncation: omitted context could contain a restriction. Long documents
    # remain with the original deterministic engine, not a model-selected subset.
    if not isinstance(value,str) or not 12<=len(value)<=MAX_TEXT:raise ValueError('Career evidence outside bounded scope')
    screen(value)
    return value

def key_for(lane,source,identity,content,policy,reason):
    if lane not in LANES or reason not in (GIG_REASONS if lane=='gigs' else OPPORTUNITY_REASONS):raise ValueError('Not an ambiguous career candidate')
    evidence_text(content)
    return digest([VERSION,lane,source,identity,content,policy,reason])

def slot_for(lane,key):
    if lane not in LANES or not re.fullmatch('[0-9a-f]{64}',key):raise ValueError('Invalid career cache identity')
    return LANES.index(lane)*(SLOTS//2)+int(key[:8],16)%(SLOTS//2)

def checked_span(text,start,length):
    """Require an entire, contiguous, wrapped clause (not a favorable substring)."""
    evidence_text(text)
    if type(start) is not int or type(length) is not int or not 12<=length<=MAX_QUOTE or not 0<=start<=len(text)-length:raise ValueError('Invalid citation')
    end=start+length;quote=text[start:end]
    if '\n' not in quote or quote.count('\n')>2 or not quote.strip()==quote:raise ValueError('Not a complete wrapped clause')
    if start and text[start-1]!='\n':raise ValueError('Citation starts inside a line')
    if end<len(text) and text[end]!='\n':raise ValueError('Citation ends inside a line')
    normalized=' '.join(quote.split());screen(normalized)
    # Restrict to standalone, independently recognizable explicit statements.
    if not EXPLICIT.fullmatch(normalized.rstrip('.!')) or QUALIFIER.search(normalized):raise ValueError('No independent positive evidence')
    # Nearby continuation or qualification makes a model-selected line unsafe.
    # All original text also goes through the full deterministic evaluator.
    adjacent=' '.join((text[max(0,start-240):start]+text[end:min(len(text),end+240)]).split())
    if QUALIFIER.search(adjacent) and re.search(r'\b(?:eligib\w*|experience|applicants?|candidates?|countries|nationalit\w*|remote)\b',adjacent,re.I):raise ValueError('Context requires independent review')
    whole=' '.join(text.split())
    if re.search(r'\b(?:not (?:eligible|open to|welcome|suitable)|ineligible|cannot apply|may not apply|no longer accepting|applications? (?:are |is )?closed|(?:applicants?|candidates?|students?) (?:from|in) .{0,70} (?:only|exclusively)|restricted to|must (?:reside|live|be based)|(?:application|registration|processing|recruitment) fee (?:is )?required)\b',whole,re.I):raise ValueError('Whole-source exclusion or restriction')
    return normalized

def possible_citation(text):
    # Cheap admission prefilter: no inference on text without any wrapped clause.
    if not isinstance(text,str) or not 12<=len(text)<=MAX_TEXT or '\n' not in text:return False
    lines=text.split('\n')
    return any(EXPLICIT.fullmatch(' '.join(' '.join(lines[i:i+n]).split()).rstrip('.!')) for i in range(len(lines)) for n in (2,3) if i+n<=len(lines))

def parse_selection(raw,text):
    if not isinstance(raw,dict) or raw.get('done') is not True or raw.get('done_reason')!='stop' or not isinstance(raw.get('response'),str) or len(raw['response'])>1024:raise ValueError('Incomplete career selection')
    def unique(pairs):
        out={}
        for k,v in pairs:
            if k in out:raise ValueError('Duplicate selection key')
            out[k]=v
        return out
    obj=json.loads(raw['response'],object_pairs_hook=unique)
    if not isinstance(obj,dict) or set(obj)!={'quote'} or not isinstance(obj['quote'],str):raise ValueError('Invalid career selection')
    quote=obj['quote']
    if not quote:return None
    start=text.find(quote)
    if start<0 or text.find(quote,start+1)>=0:raise ValueError('Nonverbatim or ambiguous citation')
    checked_span(text,start,len(quote))
    return start,len(quote)

def safe_daily_seconds(record,policy,now):
    if not isinstance(record,dict) or set(record)!={'version','owner_reviewed','model_digest','acceptance_sha256','safe_daily_seconds','expires_at'} or type(record['version']) is not int or record['version']!=1 or record['owner_reviewed'] is not True:raise ValueError('Discovery compute acceptance required')
    if record['model_digest']!=policy['digest'] or record['acceptance_sha256']!=policy['evidence_sha256']:raise ValueError('Discovery acceptance identity changed')
    n=record['safe_daily_seconds']
    expiry=datetime.fromisoformat(record['expires_at'].replace('Z','+00:00'))
    model_expiry=datetime.fromisoformat(policy['expires_at'].replace('Z','+00:00'))
    if type(n) is not int or not 1<=n<=policy.get('safe_daily_seconds',86400) or expiry.utcoffset() is None or not now<expiry<=model_expiry:raise ValueError('Invalid measured capacity or expiry')
    return n

def reserve_amount(previous_day,used,day,safe_seconds):
    if any(type(v) is not int or v<0 for v in (previous_day,used,day,safe_seconds)) or previous_day>day or safe_seconds>86400:raise ValueError('Invalid discovery budget')
    # Each engine gets at most 5% of measured safe capacity. Combined <=10%.
    # A busy lane cannot exhaust the other lane's share.
    used=used if previous_day==day else 0
    if used+RESERVE_SECONDS>safe_seconds//20:raise ValueError('Career discovery daily allocation exhausted')
    return used+RESERVE_SECONDS

def augment(text,quote):
    """Reconstruct only a checked wrapped clause from the current text.
    Return the full original text plus the whitespace-normalized evidence. An
    arbitrary caller-supplied string is not sufficient to affect qualification.
    """
    if not isinstance(quote,str):raise ValueError('Invalid recovery evidence')
    lines=text.split('\n');matches=[];offset=0
    for i,line in enumerate(lines):
        for n in (2,3):
            if i+n<=len(lines):
                raw='\n'.join(lines[i:i+n])
                if ' '.join(raw.split())==quote:
                    try:checked_span(text,offset,len(raw))
                    except ValueError:continue
                    matches.append(raw)
        offset+=len(line)+1
    if len(matches)!=1:raise ValueError('Recovery citation missing or ambiguous')
    return text+'\n'+quote
