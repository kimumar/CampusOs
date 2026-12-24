"""Deterministic protected-competition integrity primitives; no external AI or monitoring."""
from .championship_rules_r101 import digest, private_presentation, canonical_answers, score


def protected(config, *, designated=False, league=False, qualification=False):
    """Do not infer championship status from a rank, certificate, generic team or university mode."""
    return (config['cash'] > 0 or any(p > 0 for p in config.get('position_pools', []))
            or config['kind'] == 'battle_of_universities' or designated is True
            or league is True or qualification is True)


def next_question(questions, attempt, commits):
    """Replay contiguous commits in server presentation order; no answers/keys on wire."""
    ordered = private_presentation(questions, attempt['identity'], attempt['transport_map'])
    answers = {}; seen = set()
    if len(commits) > len(ordered):
        raise ValueError('Too many protected answer receipts')
    for index, receipt in enumerate(commits):
        token = ordered[index]['id']
        if receipt['index'] != index or receipt['question'] != token or token in seen:
            raise ValueError('Noncontiguous protected answer history')
        seen.add(token)
        answer = receipt['answer']
        if answer is not None:
            answers.update(canonical_answers(questions, {token:answer}, attempt['transport_map']))
    index = len(commits)
    return (ordered[index:index+1], answers, index, len(ordered))


def required_verifications(result, *, qualification=False):
    """Verify every contributing member of any award group, including tied and lower cash positions.
    Qualification rounds conservatively verify every positive-scoring entrant before the final
    can be used to select representatives. This may defer qualification when staffing is scarce.
    """
    winners=set(result['winners']); required=set(winners)
    for group in result['board']:
        positive=set(group['positive'])
        if qualification or winners.intersection(positive):required.update(positive)
    return sorted(required)


def receipt_digest(attempt, question, index, answer):
    return digest({'attempt':attempt,'question':question,'index':index,'answer':answer})


def equivalent_forms(base, raw, config, duration, appeal_hours, team_size):
    """Reviewed full-paper alternatives. Structural equivalence is checked; humans attest difficulty and key correctness."""
    from .championship_rules_r101 import bank
    if not isinstance(raw,list) or not 1<=len(raw)<=3:
        raise ValueError('Supply one to three independently reviewed alternative forms')
    weights=sorted(q['points'] for q in base)
    prompts={' '.join(q['prompt'].casefold().split()) for q in base}
    forms=[base]
    for form in raw:
        clean=bank(form,duration,appeal_hours,team_size,config)['questions']
        if sorted(q['points'] for q in clean)!=weights:raise ValueError('Equivalent form weights must match')
        keys={' '.join(q['prompt'].casefold().split()) for q in clean}
        if prompts.intersection(keys):raise ValueError('Forms must contain distinct reviewed prompts')
        prompts.update(keys);forms.append(clean)
    return forms


def chosen_form(base, alternatives, attempt):
    """Freeze exact selected form and verify its digest on every presentation and score readback."""
    if 'form_index' not in attempt:
        if 'form_digest' in attempt:raise ValueError('Incomplete frozen form binding')
        return base  # historical attempt
    index=attempt['form_index']
    if type(index) is not int or not 0<=index<len(alternatives):raise ValueError('Invalid frozen form index')
    form=alternatives[index]
    if digest(form)!=attempt.get('form_digest'):raise ValueError('Frozen question form changed')
    return form


def committed_score(questions,attempt,commits):
    """A timeout retains already committed points, with omitted questions scoring zero."""
    _,answers,index,total=next_question(questions,attempt,commits)
    return score(questions,answers),index,total

# Bounded, advisory client evidence. No device fingerprint, clipboard content,
# client clock, other-app identity or raw IP is accepted.
ADVISORY_EVENTS = frozenset({'hidden','blur','fullscreen_exit','copy_attempt','paste_attempt','background','resume'})
ADVISORY_LIMIT = 32


def advisory_event(kind, identity):
    import re
    if not isinstance(kind,str) or kind not in ADVISORY_EVENTS or not isinstance(identity,str) or not re.fullmatch(r'[0-9a-f]{32}',identity):
        raise ValueError('Invalid advisory event')
    return kind, identity


def advisory_signals(events):
    from collections import Counter
    if len(events)>ADVISORY_LIMIT:raise ValueError('Advisory evidence limit exceeded')
    seen=set();counts=Counter()
    for event in events:
        kind,identity=advisory_event(event['event'],event['event_id'])
        if identity in seen:raise ValueError('Duplicate advisory evidence')
        seen.add(identity);counts[kind]+=1
    signals=[]
    if max(counts['hidden'],counts['background'],counts['blur'])>=3:
        signals.append({'code':'repeated_focus_loss','reason':'Repeated client-reported focus loss; calls, accessibility and connection issues are possible.'})
    if counts['paste_attempt']>=3:
        signals.append({'code':'repeated_paste_attempt','reason':'Repeated paste attempts reported; assistive input and legitimate editing are possible.'})
    return signals


def pace_signals(elapsed_seconds, committed, correct, total):
    """Conservative server-derived pace indicator, never a score or sanction."""
    if type(committed) is not int or type(correct) is not int or type(total) is not int or not 0<=correct<=committed<=total<=40 or elapsed_seconds<0:raise ValueError('Invalid pace evidence')
    if committed>=10 and correct*10>=9*committed and elapsed_seconds<2*committed:
        return [{'code':'fast_high_accuracy','reason':'At least ten committed responses with high accuracy and under two seconds per response on average; review context and accessibility before drawing conclusions.'}]
    return []


def distinctive_code_signature(source):
    """Exact lexical signature ignoring whitespace; exclude short/common-template samples.
    Does not execute code, rename variables or claim semantic plagiarism detection.
    """
    import re
    if not isinstance(source,str) or len(source.encode('utf-8'))>8192:raise ValueError('Invalid bounded source')
    tokens=re.findall(r'[A-Za-z_][A-Za-z_0-9]*|\d+|[^\s]',source)
    if len(tokens)<80 or len(set(tokens))<25:return None
    return digest(tokens)


def rare_matches(signatures):
    """Only small matching groups within a meaningful sample; common templates ignored."""
    if not isinstance(signatures,dict) or len(signatures)>100:raise ValueError('Signature sample too large')
    from collections import defaultdict
    groups=defaultdict(list);usable=0
    for uid,sig in signatures.items():
        if sig is not None:
            groups[sig].append(uid);usable+=1
    if usable<10:return set()
    return {uid for group in groups.values() if 2<=len(group)<=max(2,usable//5) for uid in group}


def distinctive_wrong_signature(questions,answers):
    wrong=[(q['prompt'],q['options'][answers[q['id']]]) for q in questions if q['id'] in answers and answers[q['id']]!=q['correct']]
    # Five shared wrong choices is an advisory signal, not proof. Use same paper only.
    if len(wrong)<5:return None
    return digest(sorted(wrong))


def bounded_rare_matches(signatures,limit=1000):
    from collections import Counter
    if len(signatures)>limit:raise ValueError('Risk sample exceeds bound')
    counts=Counter(v for v in signatures.values() if v is not None);usable=sum(counts.values())
    if usable<10:return set()
    return {uid for uid,sig in signatures.items() if sig is not None and 2<=counts[sig]<=max(2,usable//5)}
