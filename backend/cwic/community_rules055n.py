"""Deterministic participant transitions; no inferred or delegated privileges."""
def mentorship_transition(status,role,action):
    if role not in {'learner','mentor'}:raise ValueError('Participant required')
    if status=='requested' and role=='mentor' and action in {'accept','decline'}:return 'accepted' if action=='accept' else 'declined'
    if status in {'requested','accepted'} and action=='close':return 'closed'
    raise ValueError('Invalid mentorship transition')
