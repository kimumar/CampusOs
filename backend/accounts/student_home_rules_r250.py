"""Bounded read-only summary of existing validated metadata; never infer grades."""
from zoneinfo import ZoneInfo
from .academic_sync_rules_r98 import timestamp

MAX_RECORDS=100
LAGOS=ZoneInfo('Africa/Lagos')

def today_counts(rows,kind,now):
    if kind not in ('lecture','task','course') or now.utcoffset() is None:
        raise ValueError('Invalid summary scope')
    if len(rows)>MAX_RECORDS:return None
    day=now.astimezone(LAGOS).date()
    count=0
    for row in rows:
        if row.get('deleted') or row.get('review_required') or row.get('revision',0)<=0 or row.get('kind')!=kind:
            return None
        p=row.get('payload',{})
        try:
            if kind=='lecture':
                if type(p['day']) is not int or not 1<=p['day']<=7:return None
                count+=p['day']==day.isoweekday()
            elif kind=='task':
                if type(p['done']) is not bool:return None
                count+=not p['done'] and timestamp(p['due_at']).astimezone(LAGOS).date()==day
            else:count+=1
        except (KeyError,TypeError,ValueError,OverflowError):return None
    return count
