"""Exact revision protocol; never infer deletes from omissions or timestamps."""
import json
import hashlib
import re
from datetime import datetime, timezone, timedelta

MAX_ROWS=40
MAX_BYTES=256*1024
LEGACY_KINDS={'course','lecture'}
KINDS=LEGACY_KINDS|{'task'}
FIELDS={
 'course':{'id','code','title','units','created_at','updated_at','is_deleted','sync_version'},
 'lecture':{'id','course_id','manual_course_code','manual_course_title','day','start_minute','end_minute','venue','lecturer','created_at','updated_at','is_deleted','sync_version'},
 'task':{'id','title','kind','due_at','course_id','course_name','course_code','done','completed_at','created_at','updated_at','is_deleted'},
}

def timestamp(value):
    if not isinstance(value,str) or len(value)>48:raise ValueError('Invalid timestamp')
    try:at=datetime.fromisoformat(value.replace('Z','+00:00'))
    except ValueError:raise ValueError('Invalid timestamp') from None
    if at.utcoffset() is None:raise ValueError('Timezone required')
    return at

def metadata(kind,rid,payload,deleted):
    if kind not in KINDS or not isinstance(rid,str) or not 1<=len(rid)<=100 or not isinstance(payload,dict) or payload.get('id')!=rid or type(deleted) is not bool:
        raise ValueError('Invalid metadata identity')
    if any(c in rid for c in ('\x00','\n','\r')):raise ValueError('Invalid record identity')
    at=timestamp(payload.get('updated_at'))
    if set(payload)-FIELDS[kind]:raise ValueError('Unexpected metadata fields')
    if deleted:return {'id':rid,'updated_at':at.astimezone(timezone.utc).isoformat(),'is_deleted':True}
    if set(payload)-FIELDS[kind] or payload.get('is_deleted',False) is not False:raise ValueError('Unexpected metadata fields')
    created=timestamp(payload.get('created_at'))
    if created>at:raise ValueError('Creation follows modification')
    def text(field,limit,required=False):
        v=payload.get(field,'')
        if not isinstance(v,str) or len(v)>limit or (required and not v.strip()) or v.lower().startswith('data:'):raise ValueError('Invalid metadata field: '+field)
    def number(field,lo,hi):
        v=payload.get(field)
        if type(v) is not int or not lo<=v<=hi:raise ValueError('Invalid metadata field: '+field)
    if kind=='course':
        text('code',80,True);text('title',240,True);number('units',0,100)
    elif kind=='task':
        text('title',240,True)
        if payload.get('kind') not in ('assignment','exam','test'):raise ValueError('Invalid task type')
        for field in ('course_id','course_name','course_code'):text(field,240)
        timestamp(payload.get('due_at'))
        if type(payload.get('done')) is not bool:raise ValueError('Invalid completion state')
        if payload['done']:
            completed=timestamp(payload.get('completed_at'))
            if not created<=completed<=at:raise ValueError('Invalid completion chronology')
        elif payload.get('completed_at','')!='':raise ValueError('Conflicting completion state')
    else:
        for field in ('course_id','manual_course_code','manual_course_title','venue','lecturer'):text(field,240)
        if not (payload.get('course_id') or payload.get('manual_course_code')):raise ValueError('Course required')
        number('day',1,7);number('start_minute',0,1439);number('end_minute',1,1440)
        if payload['end_minute']<=payload['start_minute']:raise ValueError('Invalid lecture interval')
    # Never trust the client's legacy sync_version as a server revision.
    return {**{k:v for k,v in payload.items() if k!='sync_version'},'created_at':created.astimezone(timezone.utc).isoformat(),'updated_at':at.astimezone(timezone.utc).isoformat(),'is_deleted':False}

def validate_batch(rows,now,kinds=KINDS):
    if not isinstance(rows,list) or len(rows)>MAX_ROWS:raise ValueError('Too many changes')
    if len(json.dumps(rows,ensure_ascii=True).encode('ascii'))>MAX_BYTES:raise ValueError('Change batch too large')
    seen=set();result=[]
    for item in rows:
        if not isinstance(item,dict) or set(item)!={'kind','id','expected_revision','expected_digest','deleted','payload'}:raise ValueError('Invalid change')
        kind,rid,expected,deleted=item['kind'],item['id'],item['expected_revision'],item['deleted']
        if type(expected) is not int or not 0<=expected<2**63:raise ValueError('Invalid expected revision')
        digest=item['expected_digest']
        if (expected==0 and digest is not None) or (expected>0 and (not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest))):raise ValueError('Invalid base digest')
        raw=item['payload']
        if not isinstance(kind,str) or kind not in kinds or not isinstance(raw,dict) or ('is_deleted' in raw and raw['is_deleted'] is not deleted):raise ValueError('Invalid metadata type or conflicting deletion flags')
        payload=metadata(kind,rid,raw,deleted)
        if timestamp(payload['updated_at'])>now+timedelta(minutes=5):raise ValueError('Future timestamp')
        if (kind,rid) in seen:raise ValueError('Duplicate change')
        seen.add((kind,rid));result.append((kind,rid,expected,digest,deleted,payload))
    return result

def payload_digest(payload):
    return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()

def decision(current_revision,current_deleted,current_payload,expected,expected_digest,deleted,payload):
    # A damaged or legacy zero-revision tombstone is still authoritative.
    if current_deleted and not deleted:return 'conflict'
    if current_payload is not None and not current_revision:return 'conflict'
    if expected>current_revision or (expected==current_revision and current_revision and payload_digest(current_payload)!=expected_digest):return 'conflict'
    if current_revision and current_deleted==deleted and current_payload==payload:return 'accepted'
    if current_revision!=expected or (current_revision and payload_digest(current_payload)!=expected_digest):return 'conflict'
    return 'write'


def cursor_witness(row):
    """Only identity, version and digest; no private payload in signed cursor."""
    if not row or row.get('review_required') or type(row.get('revision')) is not int or row['revision']<=0:
        raise ValueError('Revision witness requires review')
    return [row['kind'],row['id'],row['revision'],row['digest'],row['deleted']]


def witness_matches(prior,current):
    if not isinstance(prior,list) or len(prior)!=5 or not isinstance(prior[0],str) or prior[0] not in KINDS or not isinstance(prior[1],str) or type(prior[2]) is not int or prior[2]<=0 or not isinstance(prior[3],str) or not re.fullmatch(r'[0-9a-f]{64}',prior[3]) or type(prior[4]) is not bool:
        return False
    try: observed=cursor_witness(current)
    except (ValueError,KeyError,TypeError):return False
    if prior[:2]!=observed[:2] or observed[2]<prior[2] or (prior[4] and not observed[4]):return False
    return observed==prior if observed[2]==prior[2] else True


def validate_witnesses(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_ROWS:raise ValueError('Invalid witness batch')
    seen=set()
    for w in rows:
        if (not isinstance(w,list) or len(w)!=5 or not isinstance(w[0],str) or w[0] not in KINDS or
            not isinstance(w[1],str) or not 1<=len(w[1])<=100 or any(c in w[1] for c in ('\x00','\n','\r')) or
            type(w[2]) is not int or not 0<w[2]<2**63 or not isinstance(w[3],str) or
            not re.fullmatch(r'[0-9a-f]{64}',w[3]) or type(w[4]) is not bool):raise ValueError('Invalid witness')
        identity=tuple(w[:2])
        if identity in seen:raise ValueError('Duplicate witness')
        seen.add(identity)
    return rows
