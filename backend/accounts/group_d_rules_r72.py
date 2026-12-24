"""Pure frozen-roster and submission chronology checks used by final adjudication."""
from zoneinfo import ZoneInfo
from .group_d_rules_r70 import PROOF_BUDGET

def adjudication_history(config,start,end,roster,submissions,revisions):
    if not start<end or len(roster)>config['limit']:raise ValueError('Invalid competition window or roster size')
    members={};seen_groups=set();labels={}
    for pk,when,p in roster:
        uid=p['entrant'];group=p['group']
        if uid in members or when>=start or not group or not p['label'] or not p['unit']:raise ValueError('Invalid frozen roster')
        if config['mode']=='individual' and group in seen_groups:raise ValueError('Individual entrants cannot share a group')
        if group in labels and labels[group]!=p['label']:raise ValueError('Inconsistent frozen group label')
        seen_groups.add(group);labels[group]=p['label'];members[uid]=(pk,when)
    ids={};digests=set();counts={};sizes={}
    for pk,when,p in submissions:
        uid=p['entrant'];prior=members.get(uid);day=when.astimezone(ZoneInfo('Africa/Lagos')).date().isoformat()
        if not prior or prior[0]>=pk or prior[1]>when or not start<=when<end or p['day']!=day or pk in ids or p['digest'] in digests:raise ValueError('Invalid submission chronology or duplicate proof')
        counts[uid]=counts.get(uid,0)+1
        n=p['size']
        if type(n) is not int or n<0:raise ValueError('Invalid proof size')
        sizes[uid]=sizes.get(uid,0)+n
        if counts[uid]>100 or sizes[uid]>PROOF_BUDGET:raise ValueError('Submission count or storage exceeds roster policy')
        ids[pk]=when;digests.add(p['digest'])
    for pk,when,p in revisions:
        sid=p['submission']
        if sid not in ids or pk<=sid or when<ids[sid]:raise ValueError('Score predates its submission')
    return True
