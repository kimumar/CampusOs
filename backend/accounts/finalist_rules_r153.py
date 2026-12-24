"""Portable finalist verification rules; no automated disqualification or award authority."""
from .campaign_rules_r64 import text
from .championship_rules_r101 import digest

MODES={'academic':('fresh_problem','reasoning'), 'coding':('explanation','live_modification','exact_output'), 'innovation':('defense','fresh_problem'), 'activity':('evidence','reasoning')}


def normalized(value):
    return ' '.join(value.casefold().split())


def challenge(mode, tasks, previous_prompts=()):
    if mode not in MODES or not isinstance(tasks,dict) or set(tasks)!=set(MODES[mode]):raise ValueError('Complete verification rubric required')
    cleaned={k:text(tasks[k],1000) for k in MODES[mode]}
    prompts=[normalized(v) for v in cleaned.values()]
    if len(set(prompts))!=len(prompts) or set(prompts).intersection(normalized(v) for v in previous_prompts):raise ValueError('Use distinct previously unseen tasks')
    return {'mode':mode,'tasks':cleaned,'rubric':list(MODES[mode])}


def assessment(case, checks):
    if not isinstance(checks,dict) or set(checks)!=set(case['challenge']['rubric']) or any(type(v) is not bool for v in checks.values()):raise ValueError('Every frozen verification criterion must be evaluated')
    return 'passed' if all(checks.values()) else 'not_passed'


def distinct_roles(reviewer,appeal_reviewer,excluded):
    if not isinstance(reviewer,str) or not isinstance(appeal_reviewer,str) or not reviewer or not appeal_reviewer or reviewer==appeal_reviewer or reviewer in excluded or appeal_reviewer in excluded:raise ValueError('Distinct independent reviewers required')


def case_digest(payload):
    return digest({k:payload[k] for k in ('campaign','entrant','entry','configuration','board_digest','reviewer','appeal_reviewer','challenge','review_digest','duration_seconds','previous_case','entrant_evidence') if k in payload})
