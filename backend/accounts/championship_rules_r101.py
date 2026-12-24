"""Pure frozen timed-assessment and appeal policies. No payment or user data I/O."""
import hashlib
import json
from datetime import timedelta


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def bank(raw, duration, appeal_hours, team_size, config):
    if type(duration) is not int or not 60 <= duration <= 7200 or type(appeal_hours) is not int or not 24 <= appeal_hours <= 168:
        raise ValueError('Timed assessment and appeal limits')
    if config['kind']=='academic_consistency_30':raise ValueError('Daily consistency uses reviewed evidence, not this timed mode')
    if type(team_size) is not int or not 0 <= team_size <= 50 or (team_size and (config['mode'] not in ('team','department','university') or config['minimum']!=team_size)):
        raise ValueError('Equal roster size must match minimum group size')
    if not isinstance(raw,list) or not 2<=len(raw)<=40:raise ValueError('Enter 2–40 questions')
    clean=[];ids=set();prompts=set();total=0
    for q in raw:
        if not isinstance(q,dict) or set(q)!={'id','prompt','options','correct','points'}:raise ValueError('Invalid question schema')
        qid,prompt,options,correct,points=(q[k] for k in ('id','prompt','options','correct','points'))
        if not isinstance(qid,str) or not 1<=len(qid)<=40 or not qid.isascii() or not qid.replace('-','').replace('_','').isalnum() or qid in ids:raise ValueError('Invalid or duplicate question identifier')
        if not isinstance(prompt,str) or not 1<=len(prompt.strip())<=1000 or ' '.join(prompt.casefold().split()) in prompts:raise ValueError('Invalid or repeated question prompt')
        if not isinstance(options,list) or len(options)!=4 or any(not isinstance(x,str) or not 1<=len(x.strip())<=300 for x in options) or len({' '.join(x.casefold().split()) for x in options})!=4:raise ValueError('Four distinct options required')
        if type(correct) is not int or not 0<=correct<4 or type(points) is not int or not 1<=points<=config['maximum']:raise ValueError('Invalid key or score weight')
        ids.add(qid);prompts.add(' '.join(prompt.casefold().split()));total+=points
        clean.append({'id':qid,'prompt':prompt.strip(),'options':[x.strip() for x in options],'correct':correct,'points':points})
    if total!=config['maximum']:raise ValueError('Question points must sum to configured maximum')
    return {'questions':clean,'duration':duration,'appeal_hours':appeal_hours,'team_size':team_size}


def presentation(questions, nonce):
    def key(value):return hashlib.sha256(f'{nonce}:{value}'.encode()).digest()
    return [{'id':q['id'],'prompt':q['prompt'],'options':[{'id':i,'text':q['options'][i]} for i in sorted(range(4),key=lambda i:key(f"{q['id']}:{i}"))],'points':q['points']} for q in sorted(questions,key=lambda q:key(q['id']))]


def attempt_mapping(questions):
    """Server-only random transport identifiers; no stable answer index on the wire."""
    from uuid import uuid4
    from secrets import randbelow
    result={}
    for q in questions:
        options=[]
        while len(options)<4:
            token=randbelow(2**31-1)+1
            if token not in options:options.append(token)
        result[q['id']]={'id':uuid4().hex,'options':options}
    validate_mapping(questions,result)
    return result


def validate_mapping(questions,mapping):
    import re
    if not isinstance(mapping,dict) or set(mapping)!={q['id'] for q in questions}:raise ValueError('Invalid assessment transport map')
    seen=set()
    for row in mapping.values():
        if not isinstance(row,dict) or set(row)!={'id','options'} or not isinstance(row['id'],str) or not re.fullmatch(r'[0-9a-f]{32}',row['id']) or row['id'] in seen:raise ValueError('Invalid transport question identifier')
        options=row['options']
        if not isinstance(options,list) or len(options)!=4 or any(type(x) is not int or not 1<=x<2**31 for x in options) or len(set(options))!=4:raise ValueError('Invalid transport answer identifier')
        seen.add(row['id'])
    return mapping


def private_presentation(questions,nonce,mapping):
    validate_mapping(questions,mapping)
    rows=presentation(questions,nonce)
    for row in rows:
        entry=mapping[row['id']];row['id']=entry['id']
        for option in row['options']:option['id']=entry['options'][option['id']]
    return rows


def canonical_answers(questions,answers,mapping):
    if mapping is None:
        score(questions,answers)
        return answers
    validate_mapping(questions,mapping)
    by_token={v['id']:(k,v['options']) for k,v in mapping.items()}
    if not isinstance(answers,dict) or set(answers)-set(by_token):raise ValueError('Invalid attempt answer identifiers')
    result={}
    for token,value in answers.items():
        qid,options=by_token[token]
        if type(value) is not int or value not in options:raise ValueError('Invalid attempt answer identifier')
        result[qid]=options.index(value)
    return result


def score(questions, answers):
    if not isinstance(answers,dict) or set(answers)-{q['id'] for q in questions} or any(type(v) is not int or not 0<=v<4 for v in answers.values()):raise ValueError('Invalid assessment answers')
    return sum(q['points'] for q in questions if answers.get(q['id'])==q['correct'])


def deadline(start,end,seconds):return min(start+timedelta(seconds=seconds),end)


def appeal_deadline(end,hours):return end+timedelta(hours=hours)


def select_representatives(rows, size):
    """Select top N positive-scoring students per university from reviewed rows.
    Refuse ties across the cutoff rather than invent a hidden tie-breaker.
    """
    from fractions import Fraction
    if type(size) is not int or not 1<=size<=50 or not isinstance(rows,list) or len(rows)>1000:raise ValueError('Invalid qualifying roster')
    groups={};seen=set()
    for row in rows:
        uid,university,numerator,denominator=row
        if not isinstance(uid,str) or not uid or uid in seen or not isinstance(university,str) or not university or type(numerator) is not int or type(denominator) is not int or numerator<0 or denominator<1:raise ValueError('Invalid qualifier score')
        seen.add(uid)
        if numerator:groups.setdefault(university,[]).append((Fraction(numerator,denominator),uid))
    selected={}
    for university,entrants in groups.items():
        if len(entrants)<size:continue
        ranked=sorted(entrants,key=lambda x:(-x[0],x[1]))
        if len(ranked)>size and ranked[size-1][0]==ranked[size][0]:raise ValueError('Review cutoff tie in a separate qualification round')
        selected[university]=[uid for _,uid in ranked[:size]]
    if len(selected)<2:raise ValueError('At least two complete university finalist groups required')
    return selected


def submission_retry(prior, *, attempt, plan, identity, answers, points, started, submitted, deadline, recorded):
    """An already recorded result is a receipt, not permission to submit late."""
    if prior is None:return False
    if (prior.get('attempt')!=attempt or prior.get('plan')!=plan or prior.get('identity')!=identity
            or prior.get('answers')!=answers or prior.get('points')!=points
            or not started<=submitted<deadline or not submitted<=recorded):
        raise ValueError('Attempt already submitted or receipt history conflict')
    return True
