"""Consent-bound, bounded self-reported practice evidence.
No transcript, course identifiers, model-asserted mastery or server-side profile.
"""
RATINGS=('again','developing','confident')
MAX_HISTORY=8


def progression(raw):
    if type(raw) is not list or not 1<=len(raw)<=MAX_HISTORY or any(type(x) is not str or x not in RATINGS for x in raw):raise ValueError('Invalid self-rated practice history')
    # Require repeated recent evidence before extending; one difficult rating
    # is enough to suggest reinforcement, not to label a student a failure.
    recent=raw[-3:]
    if recent[-1]=='again' or recent.count('again')>=2:difficulty='foundation'
    elif len(recent)==3 and all(r=='confident' for r in recent):difficulty='extend'
    else:difficulty='reinforce'
    return {'ratings':list(raw),'suggested_difficulty':difficulty,'basis':'student_self_ratings_not_verified_mastery'}


def request_context(data,*,plus):
    if 'progression' not in data:return None
    if plus is not True or data.get('mode')!='assess' or data.get('excerpt')!='' or data.get('consent') is not True:raise PermissionError('Adaptive history requires current Plus and explicit consent')
    return progression(data['progression'])
