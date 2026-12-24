"""Pure, exact campaign configuration rules. No accounting or provider writes."""
from datetime import datetime, timedelta
from .business_rules_m09 import integer

PLACEMENTS = {
    'campus_business': ('student_deals',),
    'feature_sponsor': ('weekly_report', 'daily_missions', 'exam_rescue'),
    'corporate_sponsor': ('campus_life',),
    'challenge': ('challenges',),
    'event': ('events',),
    'employer': ('gigs',),
}
CATEGORIES = {'campus_business':'campus_business','feature_sponsor':'sponsorship',
              'corporate_sponsor':'sponsorship','challenge':'challenge',
              'event':'advertising','employer':'employer'}

def text(value, maximum):
    if not isinstance(value,str) or not 1 <= len(value.strip()) <= maximum:
        raise ValueError('Required text outside permitted length')
    return value.strip()

def package(kind, placement, amount, days, frequency):
    if kind not in PLACEMENTS or placement not in PLACEMENTS[kind]:
        raise ValueError('Unsupported campaign placement')
    return {'kind':kind,'placement':placement,'amount_kobo':integer(amount,1,10**12),
            'days':integer(days,1,365),'frequency':integer(frequency,1,10)}

def campaign_window(start, end, days):
    if not isinstance(start,datetime) or not isinstance(end,datetime) or start.utcoffset() is None or end.utcoffset() is None:
        raise ValueError('Timezone-aware schedule required')
    if not start < end or end-start > timedelta(days=days):
        raise ValueError('Campaign outside package duration')
    return start.isoformat(),end.isoformat()

def transition(state, action):
    allowed={('submitted','approve'):'approved',('submitted','reject'):'rejected',
             ('approved','pause'):'paused',('paused','resume'):'approved',
             ('approved','close'):'closed',('paused','close'):'closed'}
    try:return allowed[state,action]
    except KeyError:raise ValueError('Invalid campaign state transition') from None

def funded(*, required, collected, refunded):
    return type(required) is int and required>0 and collected==required and refunded==0
