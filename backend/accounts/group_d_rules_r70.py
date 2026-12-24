"""Pure rules shared by the sponsored competition service and tests."""
from fractions import Fraction
from .campaign_rules_r64 import text
from .business_rules_m09 import integer

TYPES=('academic_consistency_30','study_marathon','campus_brain_battle','exam_ready','digital_skills','smart_money','innovation','productivity','entrepreneurship','battle_of_universities','career_readiness','general_knowledge')
MODES=('individual','team','department','university')

def configuration(kind, mode, maximum, minimum, limit, criteria, cash, noncash):
    if kind not in TYPES or mode not in MODES or (kind=='battle_of_universities' and mode!='university'):raise ValueError('Invalid challenge type or scoring mode')
    maximum=integer(maximum,1,1000000);minimum=integer(minimum,1,1000);limit=integer(limit,minimum,1000)
    if mode=='individual' and minimum!=1:raise ValueError('Individual minimum is one')
    return dict(kind=kind,mode=mode,maximum=maximum,minimum=minimum,limit=limit,criteria=text(criteria,2000),cash=integer(cash,0,10**12),noncash=text(noncash,240) if noncash else '')

def ranks(roster, points, minimum, maximum):
    """Average over entire frozen roster, not just active entrants; exact rational ties."""
    if set(points)-set(roster):raise ValueError('Unknown entrant score')
    groups={}
    for entrant,group in roster.items():
        value=integer(points.get(entrant,0),0,maximum)
        groups.setdefault(group,[]).append((entrant,value))
    valid=[(g,Fraction(sum(v for _,v in members),len(members)),members) for g,members in groups.items() if len(members)>=minimum]
    valid.sort(key=lambda row:(-row[1],row[0]));out=[];previous=None;rank=0
    for i,(group,score,members) in enumerate(valid,1):
        if previous!=score:rank=i
        previous=score
        out.append(dict(group=group,rank=rank,numerator=score.numerator,denominator=score.denominator,members=len(members),positive=[u for u,v in members if v>0]))
    return out

def deal(title,description,terms,ends_at,now):
    if ends_at is None or ends_at.utcoffset() is None or ends_at<=now:raise ValueError('Future expiry required')
    return dict(title=text(title,120),description=text(description,600),terms=text(terms,600),ends_at=ends_at.isoformat())

# Bounded student proof. No arbitrary file names, executable rendering or financial-vault reuse.
PROOF_MAX=128*1024
PROOF_BUDGET=1024*1024

def proof(description,encoded=''):
    import base64,binascii,hashlib
    description=text(description,1000)
    if not isinstance(encoded,str) or len(encoded)>((PROOF_MAX+2)//3)*4:raise ValueError('Proof attachment exceeds 128 KiB')
    if encoded:
        try:raw=base64.b64decode(encoded,validate=True)
        except (ValueError,binascii.Error):raise ValueError('Invalid proof encoding') from None
        if not 0<len(raw)<=PROOF_MAX:raise ValueError('Invalid proof size')
        if raw.startswith(b'%PDF-'):ext='pdf'
        elif raw.startswith(b'\x89PNG\r\n\x1a\n'):ext='png'
        elif raw.startswith(b'\xff\xd8\xff'):ext='jpg'
        else:raise ValueError('Only PDF, PNG and JPEG attachments accepted')
        digest=hashlib.sha256(raw).hexdigest()
    else:
        raw=' '.join(description.casefold().split()).encode();ext='txt';digest=hashlib.sha256(raw).hexdigest()
    return dict(description=description,digest=digest,encoded=encoded,size=len(raw),ext=ext)


def checked_proof(submission, attachment=None):
    """Recompute digest and size from actual immutable bytes or normalized text."""
    encoded=''
    if submission.get('ext')!='txt':
        if not attachment or any(attachment.get(k)!=submission.get(k) for k in ('campaign','entrant','identity','digest','ext')):
            raise ValueError('Missing or mismatched private proof')
        encoded=attachment['encoded']
    elif attachment is not None:
        raise ValueError('Unexpected attachment on text proof')
    actual=proof(submission['description'],encoded)
    if any(actual[k]!=submission.get(k) for k in ('description','digest','size','ext')):
        raise ValueError('Submission evidence integrity conflict')
    return actual


def score_chain(submissions, revisions, maximum, daily=False):
    """Exact reviewed submission identity and supersession; no orphan or forked score."""
    latest={}
    for pk,score in revisions:
        sid=integer(score['submission'],1,2**63-1);integer(pk,1,2**63-1);submission=submissions.get(sid);old=latest.get(sid)
        if not submission or any(score.get(k)!=submission.get(k) for k in ('campaign','entrant','day')) or score.get('supersedes')!=(old[0] if old else 0):
            raise ValueError('Invalid score identity or revision chain')
        points=integer(score['points'],0,maximum)
        if points and (not score.get('review_digest') or score['review_digest']==submission['digest']):
            raise ValueError('Independent scoring evidence missing')
        latest[sid]=(pk,score)
    totals={};days=set()
    for _,score in latest.values():
        uid=score['entrant'];points=score['points'];totals[uid]=totals.get(uid,0)+points
        if totals[uid]>maximum:raise ValueError('Maximum score exceeded')
        if daily and points:
            key=(uid,score['day'])
            if key in days or points>maximum//30:raise ValueError('Duplicate or excessive daily score')
            days.add(key)
    return latest
