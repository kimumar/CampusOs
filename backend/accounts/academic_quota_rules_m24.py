"""M24 approved Free quota catalogue, independent of historical financial policy hashes."""
from datetime import timedelta
from zoneinfo import ZoneInfo

CATALOGUE = {'autopilot': (2, 'week'), 'catch_up': (2, 'week'), 'ocr': (5, 'week'), 'study_advanced': (3, 'week'), 'topic_mastery': (3, 'week'), 'mock': (2, 'week'), 'past_questions': (15, 'day'), 'cgpa_simulator': (2, 'week'), 'collaboration': (2, 'week'), 'quick_study': (2, 'day'), 'tomorrow_plan': (2, 'week'), 'exam_rescue': (2, 'month'), 'cv_export': (2, 'month'), 'revision_recommendations': (3, 'week'), 'regenerate_plan': (2, 'week'), 'timetable_optimization': (2, 'week'), 'report_export': (2, 'month'), 'weak_topic_revision': (2, 'week'), 'active_challenges': (2, 'active'), 'saved_cgpa_scenarios': (2, 'active'), 'collaboration_minutes': (60, 'duration'), 'insight_history_days': (14, 'history'), 'study_templates': (3, 'active')}

def defaults():
    return {k:v[0] for k,v in CATALOGUE.items()}

def validate(values):
    if not isinstance(values,dict) or set(values)!=set(CATALOGUE):raise ValueError('Complete quota configuration required')
    if any(type(v) is not int or not 0<=v<=10000 for v in values.values()):raise ValueError('Invalid Free allowance')
    return dict(values)

def window(feature, now):
    if feature not in CATALOGUE or now.tzinfo is None:raise ValueError('Invalid quota window')
    day=now.astimezone(ZoneInfo('Africa/Lagos')).date()
    period=CATALOGUE[feature][1]
    if period=='day':return day,day+timedelta(days=1)
    if period=='week':
        start=day-timedelta(days=day.weekday());return start,start+timedelta(days=7)
    if period=='month':
        start=day.replace(day=1);return start,(start.replace(day=28)+timedelta(days=4)).replace(day=1)
    raise ValueError('Not a time-based allowance')

def permits(limit, used, amount, *, unlimited=False):
    if type(amount) is not int or amount<1 or type(used) is not int or used<0 or type(limit) is not int or limit<0:raise ValueError('Invalid allowance amount')
    return unlimited or used+amount<=limit


def personal_challenge_cutoff(now, duration):
    """Personal goals use Lagos calendar dates, not rolling UTC hours.

    Expiry occurs at midnight on start date + duration; all callers use
    the same exclusive boundary for imported and newly reserved goals.
    """
    from datetime import datetime, time
    if now.utcoffset() is None or type(duration) is not int or duration < 1:
        raise ValueError('Invalid challenge clock')
    zone = ZoneInfo('Africa/Lagos')
    return datetime.combine(now.astimezone(zone).date()-timedelta(days=duration)+timedelta(days=1), time.min, tzinfo=zone)


def offline_report_state(amount, recorded, reported):
    """Never decrease server high-water or restore a prepaid unit."""
    if type(reported) is not int or not 0<=reported<=100:raise ValueError('Invalid report')
    if amount is None:return None,True
    if type(amount) is not int or type(recorded) is not int or not 0<=recorded<=amount<=100:raise ValueError('Invalid grant ledger')
    if reported<recorded or reported>amount:return recorded,True
    return reported,False
