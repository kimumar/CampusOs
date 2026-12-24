"""Bounded deterministic action intent. Never interpret generated text or tool calls."""
import re
from datetime import datetime
from types import MappingProxyType

DAYS=MappingProxyType(dict(zip(('monday','tuesday','wednesday','thursday','friday','saturday','sunday'),range(1,8))))
FEATURES=MappingProxyType({'task_complete':'planner','task_reschedule':'planner','lecture_move':'timetable','notes_find':'smart_notes','recall_find':'recall'})


def command(question):
    if type(question) is not str or not 1<=len(question.strip())<=300 or any(ord(c)<32 for c in question):return None
    q=' '.join(question.strip().split())
    def matched(pattern):return re.fullmatch(r'(?:please )?'+pattern,q,re.I)
    def bounded(s,n=100):return bool(s.strip()) and len(s)<=n
    m=matched(r'mark (?:my )?task (.{1,100}?) (?:as )?(?:complete|completed|done)\.?')
    if m:return {'kind':'task_complete','title':m[1].strip()}
    m=matched(r'reschedule (?:my )?task (.{1,100}?) to (\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2}))')
    if m:
        try:dt=datetime.fromisoformat(m[2].replace('Z','+00:00'))
        except ValueError:return None
        if dt.tzinfo is None:return None
        return {'kind':'task_reschedule','title':m[1].strip(),'due_at':dt.isoformat()}
    m=matched(r'move (?:my )?([a-z]{2,8}\s*\d{3,4}[a-z]?) lecture on ('+'|'.join(DAYS)+r') to ('+'|'.join(DAYS)+r') (\d{2}):(\d{2})[-–](\d{2}):(\d{2})')
    if m:
        h,a,j,b=map(int,m.group(4,5,6,7));start=h*60+a;end=j*60+b
        if h>23 or j>24 or a>59 or b>59 or not 0<=start<end<=1440:return None
        return {'kind':'lecture_move','code':re.sub(r'\s+','',m[1]).upper(),'old_day':DAYS[m[2].lower()],'day':DAYS[m[3].lower()],'start_minute':start,'end_minute':end}
    m=matched(r'(?:find|search for) (.{2,100}?) in my (?:(?:smart )?notes|documents|academic documents)\??') or matched(r'search my (?:(?:smart )?notes|documents|academic documents) for (.{2,100}?)\??')
    if m is None:
        m=matched(r'(?:explain|teach me|summari[sz]e|review) (.{2,100}?) (?:from|using|in|based on|according to) my (?:(?:lecture |smart |academic )?notes|documents|academic documents)\??') or matched(r'(?:explain|summari[sz]e|review) my (?:(?:lecture |smart |academic )?notes|documents|academic documents) (?:on|about) (.{2,100}?)\??')
    if m and bounded(m[1]):return {'kind':'notes_find','query':m[1].strip()}
    m=matched(r'recall (.{2,100}?) from my (?:study materials|saved material|study history)\??')
    if m and bounded(m[1]):return {'kind':'recall_find','query':m[1].strip()}
    return None


def unsupported_mutation(question):
    # Do not turn unsupported write instructions into generative work or a read.
    return bool(re.match(r'^(?:please )?(?:mark|reschedule|move|add|create|delete|remove|update|edit|change|cancel|save|set|complete|archive)\b',question,re.I)
                and re.search(r'\b(?:my|tasks?|assignments?|lectures?|courses?|timetable|schedule|notes?|grades?|planner|records?)\b',question,re.I))
