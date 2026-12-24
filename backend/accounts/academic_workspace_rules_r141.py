"""Bounded shared browser/assistant authoring over the existing metadata contract."""
import json
import math
from datetime import datetime, timezone
from .academic_sync_rules_r98 import metadata, timestamp

FEATURES = {'course':'courses','lecture':'timetable','task':'planner'}
FIELDS = {'course':('code','title','units'),
          'lecture':('course_id','manual_course_code','manual_course_title','day','start_minute','end_minute','venue','lecturer'),
          'task':('title','kind','due_at','course_id','done')}
SCALES = {5:{'A':5,'B':4,'C':3,'D':2,'E':1,'F':0},4:{'A':4,'B':3,'C':2,'D':1,'F':0}}
MAX_PAGE = 40
MAX_PROJECTION = 100


def parse_object(raw):
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:raise ValueError('Duplicate field')
            d[k]=v
        return d
    if not isinstance(raw,str) or len(raw)>8192:raise ValueError('Invalid input size')
    try:obj=json.loads(raw,object_pairs_hook=unique)
    except (ValueError,RecursionError):raise ValueError('Invalid input') from None
    if not isinstance(obj,dict):raise ValueError('Invalid input')
    return obj


def fresh_base(row, revision, digest):
    """Strict CAS, deliberately unlike recovery's harmless idempotent accept."""
    if type(revision) is not int or revision<0 or revision>=2**63: return False
    if row is None:return revision==0 and digest is None
    return (revision>0 and not row.get('review_required') and not row.get('deleted')
            and row.get('revision')==revision and row.get('digest')==digest)


def build_payload(kind,rid,fields,old,now,*,delete=False,course=None):
    if kind not in FEATURES or type(delete) is not bool:raise ValueError('Invalid record type')
    if not isinstance(fields,dict) or set(fields)!=(set() if delete else set(FIELDS[kind])):raise ValueError('Invalid fields')
    if delete and old is None:raise ValueError('Record unavailable')
    at=now.astimezone(timezone.utc).isoformat()
    if delete:return metadata(kind,rid,{'id':rid,'updated_at':at,'is_deleted':True},True)
    p={**fields,'id':rid,'created_at':old['created_at'] if old else at,'updated_at':at,'is_deleted':False}
    if kind=='course':
        if not isinstance(p['code'],str) or not isinstance(p['title'],str):raise ValueError('Invalid course text')
        p['code']=p['code'].strip().upper();p['title']=p['title'].strip()
    if kind in ('lecture','task'):
        if p['course_id']:
            if not course or course.get('id')!=p['course_id']:raise ValueError('Select your own active course')
            if kind=='lecture':p.update(manual_course_code='',manual_course_title='')
            else:p.update(course_name=course['title'],course_code=course['code'])
        elif kind=='task':p.update(course_name='',course_code='')
    if kind=='task':
        if type(p['done']) is not bool:raise ValueError('Invalid task state')
        p['due_at']=timestamp(p['due_at']).astimezone(timezone.utc).isoformat()
        p['completed_at']=(old['completed_at'] if old and old.get('done') else at) if p['done'] else ''
    return metadata(kind,rid,p,False)


def projection(scale,previous,previous_units,entries):
    if type(scale) is not int or scale not in SCALES or type(previous_units) is not int or not 0<=previous_units<=1000000 or type(previous) not in (int,float) or not math.isfinite(previous) or not 0<=previous<=scale:
        raise ValueError('Invalid previous academic record')
    if not isinstance(entries,list) or len(entries)>MAX_PROJECTION:raise ValueError('Too many selected courses')
    units=points=0
    for credit,grade in entries:
        if type(credit) is not int or not 0<=credit<=100 or not isinstance(grade,str) or grade not in SCALES[scale]:raise ValueError('Invalid grade or credit units')
        units+=credit;points+=credit*SCALES[scale][grade]
    return {'units':units,'points':points,'gpa':points/units if units else None,'cgpa':(previous*previous_units+points)/(previous_units+units) if units else None}
