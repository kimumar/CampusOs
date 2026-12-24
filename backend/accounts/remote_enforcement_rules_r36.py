"""Restrictive online feature classification. Account rights and payment recovery are exempt."""
FEATURE_ROOTS = {
    '/api/v1/auth/academic/assistant/': 'academic_coach',
    '/api/v1/auth/academic/brain-sync/': 'academic_coach',
    '/api/v1/auth/academic/exam-rescue/': 'exam_rescue',
    '/api/v1/auth/academic/questions/': 'questions',
    '/api/v1/auth/academic-progress/': 'pulse',
    '/api/v1/cwic/notifications/insights/': 'academics',
    '/api/v1/auth/growth/goals/': 'challenges',
    '/api/v1/gigs/': 'gigs',
    '/api/v1/cwic/connect/': 'connect',
    '/api/v1/cwic/circles/': 'circles',
    '/api/v1/cwic/opportunities/': 'opportunities',
    '/api/v1/cwic/worklife/': 'worklife',
}
ACADEMIC_SWITCHES=frozenset({'courses','timetable','study','smart_notes','planner','recall','cgpa','academic_report','academic_coach','exam_rescue','questions','challenges','academic_search'})
# Narrow reviewed rights routes, not a generic suffix bypass.
import re
RIGHTS_PATTERNS = (
    r'/api/v1/gigs/jobs/[0-9]+/report/',
    r'/api/v1/cwic/connect/[0-9]+/report/',
    r'/api/v1/cwic/circles/[0-9]+/posts/[0-9]+/(?:report|block)/',
)

def rights_action(path, method, data=None):
    if method in ('POST','DELETE') and any(re.fullmatch(p,path) for p in RIGHTS_PATTERNS):return True
    if method=='DELETE' and re.fullmatch(r'/api/v1/(?:cwic/circles/[0-9]+/membership|gigs/jobs/[0-9]+/(?:saved|application))/',path):return True
    return path=='/api/v1/auth/growth/goals/' and method=='POST' and hasattr(data,'get') and ((data.get('action')=='consent' and data.get('opted_in') is False) or data.get('action') in ('leave_campaign','cancel_focus'))

def route_feature(path):
    if any(re.fullmatch(p,path) for p in RIGHTS_PATTERNS) or path in ('/api/v1/gigs/access/','/api/v1/cwic/connect/membership/'):return None
    if path.startswith('/api/v1/cwic/connect/') and path.endswith('/import-preview/'):return 'connect_integration'
    return next((feature for root,feature in FEATURE_ROOTS.items() if path.startswith(root)),None)

def feature_legal_keys(feature):
    return frozenset({'terms','privacy','campus-gigs-disclaimer'} if feature=='gigs' else {'terms','privacy'})

def required_legal_keys(path):
    feature=route_feature(path)
    if path in ('/api/v1/auth/commerce/play/reserve/','/billing/start/'):
        return frozenset({'terms','privacy','subscription-refund'})
    if feature:
        return feature_legal_keys(feature)
    return frozenset()


def community_creation(path, method, data=None):
    """Reviewed new-content routes only; do not block reporting, deletion or leaving."""
    if method != 'POST':return False
    if re.fullmatch(r'/api/v1/cwic/circles/[0-9]+/mentorship/',path):
        return hasattr(data,'get') and data.get('action')=='request'
    if re.fullmatch(r'/api/v1/cwic/circles/[0-9]+/mentorship/[0-9]+/milestones/',path):
        return hasattr(data,'get') and 'id' not in data
    return bool(re.fullmatch(r'/api/v1/cwic/(?:connect|circles|circles/[0-9]+/(?:posts|sessions|invite|objectives))/',path))
