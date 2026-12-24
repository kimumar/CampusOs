"""Own metadata authoring. Explicit signed preview, strict CAS and shared sync writer."""
import uuid
from types import SimpleNamespace
from django.conf import settings
from django.core import signing
from django.db import transaction
from django.utils import timezone
from .models import AcademicRecord, StudentUser
from .academic_sync_r98 import snapshot, lock_clock, metadata_sync_service
from .academic_sync_rules_r98 import validate_batch, timestamp
from .academic_workspace_rules_r141 import FEATURES, MAX_PAGE, MAX_PROJECTION, fresh_base, build_payload, projection
from .remote_enforcement_m11_r36 import permits_feature_content

SALT='cw.academic.workspace.r141'
class Conflict(ValueError):pass


def fresh_user(user,feature):
    if not getattr(user,'is_authenticated',False):raise PermissionError('Verified student required')
    current=StudentUser.objects.filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if current is None or not permits_feature_content(current,feature):raise PermissionError('Academic feature unavailable')
    return current


def own_query(user,kind):
    return AcademicRecord.objects.filter(user=user,kind=kind)


def own_snapshot(user,kind,rid):
    row=own_query(user,kind).filter(record_id=rid).first()
    return snapshot(row) if row else None


def list_records(user,kind,after=0,limit=MAX_PAGE):
    if kind not in FEATURES or type(after) is not int or not 0<=after<2**63 or type(limit) is not int or not 1<=limit<=MAX_PAGE:raise ValueError('Invalid record page')
    owner=fresh_user(user,FEATURES[kind]); rows=list(own_query(owner,kind).filter(is_deleted=False,pk__gt=after).order_by('pk')[:limit+1])
    items=[item for r in rows[:limit] if not (item:=snapshot(r)).get('deleted')]
    fresh_user(owner,FEATURES[kind])
    return {'records':items,'next':rows[limit-1].pk if len(rows)>limit else None}


def _course(owner,cid):
    if not cid:return None
    fresh_user(owner,'courses')
    row=own_snapshot(owner,'course',cid)
    if not row or row.get('deleted') or row.get('review_required') or row['revision']<=0:raise Conflict('Course changed or unavailable')
    return row


def _validate_refs(owner,kind,payload,deleted):
    if deleted:return None
    if kind in ('lecture','task'):
        cid=payload.get('course_id','')
        if not isinstance(cid,str) or len(cid)>100:raise ValueError('Invalid course identity')
        if cid:return _course(owner,cid)
    return None


def _check_conflicts(owner,kind,payload,deleted):
    if deleted:return
    others=own_query(owner,kind).filter(is_deleted=False).exclude(record_id=payload['id'])
    # Match the existing Android manual-course and timetable guards. Recovery
    # continues to preserve legacy records instead of silently rewriting them.
    if kind=='course':
        if others.filter(payload__code__iexact=payload['code'].strip()).exists():raise Conflict('Course code already exists')
    elif kind=='lecture':
        if others.filter(payload__day=payload['day'],payload__start_minute__lt=payload['end_minute'],payload__end_minute__gt=payload['start_minute']).exists():raise Conflict('Lecture times overlap; choose another time')


def notice_preview(user,notice_id,*,lock=False):
    owner=fresh_user(user,'connect');fresh_user(owner,'connect_integration')
    from cwic.connect_preview055 import scoped_preview
    data=scoped_preview(owner,notice_id,lock=lock)
    if data is None:raise Conflict('Class announcement changed or is unavailable')
    return data


def _notice_witness(owner,kind,source_notice,*,lock=False):
    if kind not in ('task','lecture') or type(source_notice) is not list or len(source_notice)!=2 or type(source_notice[1]) is not str:raise ValueError('Invalid announcement import')
    data=notice_preview(owner,source_notice[0],lock=lock)
    if data['revision']!=source_notice[1] or data['review_only']:raise Conflict('Announcement changed or is a correction; review manually')
    return 'connect_'+kind+'_'+str(data['announcement_id'])


def preview(user,kind,draft,scope,*,source_notice=None):
    if kind not in FEATURES or not isinstance(draft,dict) or set(draft)!={'action','id','revision','digest','fields'}:raise ValueError('Invalid record change')
    owner=fresh_user(user,FEATURES[kind])
    if getattr(settings,'CW_MANUAL_BACKUP_ONLY',False):raise Conflict('This installation permits manual backup only')
    action=draft['action'];rid=draft['id'];rev=draft['revision'];digest=draft['digest']
    if action=='create':
        if rid!='' or rev!=0 or digest is not None:raise ValueError('Invalid new record')
        rid=str(uuid.uuid4());row=None
        if source_notice is not None:
            rid=_notice_witness(owner,kind,source_notice)
            if own_snapshot(owner,kind,rid) is not None:raise Conflict('Announcement already imported or archived; no overwrite')
    elif action in ('edit','delete'):
        if source_notice is not None:raise ValueError('Import must create a new record')
        if not isinstance(rid,str) or not 1<=len(rid)<=100:raise ValueError('Invalid record')
        row=own_snapshot(owner,kind,rid)
        if row is None or not fresh_base(row,rev,digest):raise Conflict('Record changed; reload and review')
    else:raise ValueError('Invalid action')
    if not isinstance(draft['fields'],dict):raise ValueError('Invalid fields')
    course=_validate_refs(owner,kind,draft['fields'],action=='delete')
    now=timezone.now();payload=build_payload(kind,rid,draft['fields'],row['payload'] if row else None,now,delete=action=='delete',course=course['payload'] if course else None)
    change={'kind':kind,'id':rid,'expected_revision':rev,'expected_digest':digest,'deleted':action=='delete','payload':payload}
    validate_batch([change],now)
    _check_conflicts(owner,kind,payload,change['deleted'])
    # Bind the referenced course revision too, including metadata used to label a task.
    witness=[course['id'],course['revision'],course['digest']] if course else None
    if source_notice is not None and kind=='task' and timestamp(payload['due_at'])<=now:raise ValueError('Confirm a future deadline')
    signed={'owner':str(owner.pk),'scope':scope,'epoch':str(owner.browser_security_epoch),'change':change,'course':witness}
    if source_notice is not None:signed['notice']=source_notice
    token=signing.dumps(signed,salt=SALT,compress=True)
    fresh_user(owner,FEATURES[kind])
    if course:fresh_user(owner,'courses')
    return {'token':token,'change':change}


@transaction.atomic
def apply(user,kind,token,scope):
    if kind not in FEATURES or not isinstance(token,str) or len(token)>16000:raise ValueError('Invalid confirmation')
    try:data=signing.loads(token,salt=SALT,max_age=300)
    except signing.BadSignature:raise Conflict('Confirmation expired or invalid') from None
    if not isinstance(data,dict) or set(data) not in ({'owner','scope','epoch','change','course'},{'owner','scope','epoch','change','course','notice'}) or data['owner']!=str(user.pk) or data['scope']!=scope or data['change'].get('kind')!=kind:raise PermissionError('Confirmation account or action changed')
    owner=StudentUser.objects.select_for_update().filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if owner is None or str(owner.browser_security_epoch)!=data['epoch']:raise PermissionError('Account or security state changed')
    fresh_user(owner,FEATURES[kind]); change=data['change']
    if getattr(settings,'CW_MANUAL_BACKUP_ONLY',False):raise Conflict('This installation permits manual backup only')
    validate_batch([change],timezone.now())
    # Same account fence as Android; real clock UPDATE also serializes SQLite.
    lock_clock(owner)
    if 'notice' in data:
        rid=_notice_witness(owner,kind,data['notice'],lock=True)
        if change['id']!=rid or change['expected_revision']!=0 or change['deleted']:raise Conflict('Invalid announcement confirmation')
        if kind=='task' and timestamp(change['payload']['due_at'])<=timezone.now():raise Conflict('Deadline passed; review again')
    row=own_snapshot(owner,kind,change['id'])
    if not fresh_base(row,change['expected_revision'],change['expected_digest']):raise Conflict('Record changed or confirmation already used')
    course=_validate_refs(owner,kind,change['payload'],change['deleted'])
    if ([course['id'],course['revision'],course['digest']] if course else None)!=data['course']:raise Conflict('Referenced course changed; review again')
    _check_conflicts(owner,kind,change['payload'],change['deleted'])
    result=metadata_sync_service(SimpleNamespace(user=owner,data={'action':'push','metadata_version':3,'consent':True,'changes':[change]}))
    if result.status_code!=200 or len(result.data.get('results',[]))!=1 or result.data['results'][0].get('state')!='accepted':raise Conflict('Record not saved; reload and review')
    # Force a changed revision on every successful confirmation, even a no-op
    # preview; otherwise recovery's idempotent accept could allow token replay.
    saved=result.data['results'][0]
    if saved['revision']==change['expected_revision']:raise Conflict('No change to save; confirmation not applied')
    fresh_user(owner,FEATURES[kind])
    if course:fresh_user(owner,'courses')
    return saved


@transaction.atomic
def grade_projection(user,raw,expected=None):
    from .academic_quota_m24 import consume
    owner=StudentUser.objects.select_for_update().filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if owner is None:raise PermissionError('Verified student required')
    fresh_user(owner,'cgpa');fresh_user(owner,'courses')
    if not isinstance(raw,dict) or set(raw)!={'scale','previous','previous_units','grades','operation'}:raise ValueError('Invalid projection')
    operation=raw['operation'];grades=raw['grades']
    if not isinstance(operation,str) or str(uuid.UUID(operation))!=operation or not isinstance(grades,dict) or len(grades)>MAX_PROJECTION or any(not isinstance(k,str) or not 1<=len(k)<=100 for k in grades):raise ValueError('Invalid projection')
    rows={r.record_id:snapshot(r) for r in own_query(owner,'course').filter(record_id__in=list(grades),is_deleted=False)}
    if set(rows)!=set(grades) or any(r.get('review_required') or r.get('deleted') or r['revision']<=0 for r in rows.values()):raise Conflict('Course changed or unavailable')
    if expected is not None and any(expected.get(k)!=[r['revision'],r['digest']] for k,r in rows.items()):raise Conflict('Selected course changed; reload the projection')
    result=projection(raw['scale'],raw['previous'],raw['previous_units'],[(rows[k]['payload']['units'],v) for k,v in grades.items()])
    if result['cgpa'] is None:raise ValueError('Select grades for positive credit units')
    # Same account ledger as Android; bind operation to exact content instead
    # of accepting a client-reused operation ID for different calculations.
    consume(owner,'cgpa_simulator',{'workspace_r141':{'operation':operation,'scale':raw['scale'],'previous':raw['previous'],'previous_units':raw['previous_units'],'grades':grades,'revisions':{k:r['revision'] for k,r in rows.items()}}},required_feature='cgpa')
    fresh_user(owner,'cgpa');fresh_user(owner,'courses');return result
