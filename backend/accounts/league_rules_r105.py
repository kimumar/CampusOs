"""Exact season ranking rules. No money, student identities or payment actions."""
from fractions import Fraction
from .business_rules_m09 import integer
from .campaign_rules_r64 import text

MAX_ROUNDS=12
MAX_UNIVERSITIES=50
PERIODS=('weekly','monthly','semester','annual')


def policy(title,period,round_ids,universities):
    if period not in PERIODS or not isinstance(round_ids,list) or not 1<=len(round_ids)<=MAX_ROUNDS or not isinstance(universities,list) or not 2<=len(universities)<=MAX_UNIVERSITIES:
        raise ValueError('Invalid season scope')
    rounds=[text(x,64) for x in round_ids]
    campuses=[integer(x,1,2**63-1) for x in universities]
    if len(set(rounds))!=len(rounds) or len(set(campuses))!=len(campuses):
        raise ValueError('Duplicate round or university')
    return {'title':text(title,120),'period':period,'rounds':rounds,'universities':sorted(campuses)}


def table(universities, rounds):
    """Each verified noncancelled round has equal weight. Absent/zero score=0.
    Score is exact normalized fraction of maximum available per member.
    No rounding before ranking; public decimal is derived for display only.
    """
    if not isinstance(universities,dict) or not 2<=len(universities)<=MAX_UNIVERSITIES or not 0<=len(rounds)<=MAX_ROUNDS:
        raise ValueError('Invalid standings scope')
    scores={u:Fraction(0) for u in universities};played={u:0 for u in universities}; wins={u:0 for u in universities};seen=set();valid=0;cancelled=0
    for r in rounds:
        cid=text(r['campaign'],64)
        if cid in seen:raise ValueError('Duplicate season round')
        seen.add(cid)
        if r['cancelled'] is True:
            if r['board']:raise ValueError('Cancelled round has scores')
            cancelled+=1;continue
        if r['cancelled'] is not False:raise ValueError('Invalid result')
        maximum=integer(r['maximum'],1,1000000);rows={}
        for row in r['board']:
            u=row['group']
            if u not in universities or u in rows:raise ValueError('Unknown or duplicate university')
            n=integer(row['numerator'],0,10**9);d=integer(row['denominator'],1,1000)
            value=Fraction(n,d*maximum)
            if value>1:raise ValueError('Score above maximum')
            rows[u]=value
        valid+=1
        best=max(rows.values(),default=Fraction(0))
        for u,value in rows.items():
            scores[u]+=value;played[u]+=1
            if best>0 and value==best:wins[u]+=1
    order=sorted(scores,key=lambda u:(-scores[u],u));out=[];previous=None;rank=0
    for index,u in enumerate(order,1):
        value=scores[u]/valid if valid else Fraction(0)
        if value!=previous:rank=index
        previous=value
        # Integer basis points for display; rank uses exact Fraction above.
        out.append({'university':u,'label':universities[u],'rank':rank if valid else None,'score_bp':int(value*10000),'rounds_played':played[u],'round_wins':wins[u],'champion':bool(valid and rank==1 and value>0)})
    return {'table':out,'completed_rounds':valid,'cancelled_rounds':cancelled}
