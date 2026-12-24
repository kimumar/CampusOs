"""Private, same-origin academic workspace; no automatic metadata upload."""
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from django.conf import settings
from django.utils import timezone
from django.core import signing
from django.http import HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from .student_web_r133 import student_route, _render, _marker_valid, _form_marker
from .academic_workspace_r141 import fresh_user, list_records, own_snapshot, preview, apply, grade_projection, Conflict, notice_preview
from .academic_workspace_rules_r141 import FEATURES, FIELDS, SCALES
from .academic_quota_m24 import QuotaExceeded
from .academic_sync_rules_r98 import timestamp

NAMES={'course':'Courses','lecture':'Timetable','task':'Assignments, tests and exams','cgpa':'CGPA simulator'}
LABELS={'code':'Course code','title':'Title','units':'Credit units','course_id':'Registered course ID (leave blank for manual/unlinked entry)','manual_course_code':'Manual course code','manual_course_title':'Manual course title','day':'Day (1=Monday, 7=Sunday)','start_minute':'Start time (HH:MM)','end_minute':'End time (HH:MM, or 24:00)','venue':'Venue','lecturer':'Lecturer','kind':'Task type','due_at':'Due date and time (Lagos time)','done':'Completion status'}


def _minute(s):
    if len(s)!=5 or s[2]!=':' or not (s[:2]+s[3:]).isdigit():raise ValueError('Invalid time')
    h,m=int(s[:2]),int(s[3:]);
    if m>=60 or h>24 or (h==24 and m):raise ValueError('Invalid time')
    return h*60+m


def _time(n):return f'{n//60:02d}:{n%60:02d}'


def _form_fields(kind,p):
    fields=[]
    for key in FIELDS[kind]:
        v=p.get(key,''); typ='text'; options=None
        if key=='units':typ='number';v=p.get(key,0)
        elif key=='day':options=[(i,n) for i,n in enumerate(('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'),1)];v=p.get(key,1)
        elif key in ('start_minute','end_minute'):v=_time(p.get(key,480 if key=='start_minute' else 540))
        elif key=='due_at':typ='datetime-local';v=timestamp(v).astimezone(ZoneInfo('Africa/Lagos')).strftime('%Y-%m-%dT%H:%M') if v else ''
        elif key=='kind':options=[(k,k.title()) for k in ('assignment','test','exam')];v=p.get(key,'assignment')
        elif key=='done':options=[('no','Pending'),('yes','Completed')];v='yes' if p.get(key) else 'no'
        fields.append({'name':key,'label':LABELS[key],'value':str(v),'type':typ,'options':[{'value':str(k),'label':n,'selected':str(k)==str(v)} for k,n in options] if options else None,'required':key in ('code','title','units','due_at','start_minute','end_minute')})
    return fields


def _draft(request,kind):
    action=request.POST.get('action');fields={}
    if action!='delete':
        for key in FIELDS[kind]:
            v=request.POST[key].strip()
            if key in ('units','day'):v=int(v)
            elif key in ('start_minute','end_minute'):v=_minute(v)
            elif key=='due_at':
                dt=datetime.strptime(v,'%Y-%m-%dT%H:%M');v=dt.replace(tzinfo=ZoneInfo('Africa/Lagos')).isoformat()
            elif key=='done':
                if v not in ('yes','no'):raise ValueError('Invalid completion state')
                v=v=='yes'
            fields[key]=v
    return {'action':action,'id':request.POST.get('record_id',''),'revision':int(request.POST.get('revision','0')),'digest':request.POST.get('digest') or None,'fields':fields}


def _display(kind,row,course_labels=None):
    if row.get('review_required') or row['revision']<=0:return {**row,'review_required':True}
    p=row['payload'];display=dict(p)
    if kind=='lecture':display.update(course_label=(course_labels or {}).get(p.get('course_id'), ''),start=_time(p['start_minute']),end=_time(p['end_minute']),day_name=('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday')[p['day']-1])
    if kind=='task':display['due_local']=timestamp(p['due_at']).astimezone(ZoneInfo('Africa/Lagos')).strftime('%d %b %Y, %H:%M WAT')
    if kind in ('lecture','task'):
        from cwic.academic_reminders_r183 import preview
        now=timezone.now().astimezone(ZoneInfo('Africa/Lagos'))
        if kind=='lecture':
            event=(now.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=(p['day']-now.isoweekday())%7,minutes=p['start_minute']))
            if event<=now:event+=timedelta(days=7)
            event_kind='class'
        else:
            event=timestamp(p['due_at']).astimezone(ZoneInfo('Africa/Lagos'));event_kind='exam' if p['kind'] in ('exam','test') else 'assignment'
        display['reminder_preview']=[] if p.get('done') else [{'at':r['at'].strftime('%d %b %Y, %H:%M WAT'),'lead':r['lead_minutes']} for r in preview(event_kind,event,now)]
    return {**row,'display':display}


def _render_workspace(request,kind,**extra):
    return _render(request,screen='academic_workspace',kind=kind,heading=NAMES[kind],sections=NAMES.items(),**extra)


@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def workspace(request,kind='course'):
    if kind not in NAMES:return HttpResponseBadRequest('Unknown academic section.')
    try:
        fresh_user(request.user,'cgpa' if kind=='cgpa' else FEATURES[kind])
        if request.method=='POST' and not _marker_valid(request):return HttpResponseForbidden('Account changed. Reload.')
        if kind=='cgpa':return _cgpa(request)
        if request.method=='POST':
            phase=request.POST.get('phase')
            if phase=='preview':
                source=None
                if 'notice_id' in request.POST or 'notice_revision' in request.POST:
                    if any(len(request.POST.getlist(k))!=1 for k in ('notice_id','notice_revision')):raise ValueError('Invalid announcement preview')
                    source=[int(request.POST['notice_id']),request.POST['notice_revision']]
                reviewed=preview(request.user,kind,_draft(request,kind),_form_marker(request),source_notice=source)
                return _render_workspace(request,kind,reviewed=reviewed,review_fields=reviewed['change']['payload'].items())
            if phase=='apply':
                apply(request.user,kind,request.POST.get('token',''),_form_marker(request))
                return redirect('cw_student_academic_r141',kind=kind)
            return HttpResponseBadRequest('Explicit preview and confirmation required.')
        after=int(request.GET.get('after','0'));page=list_records(request.user,kind,after)
        source=None; initial={}
        if 'import_notice' in request.GET:
            if kind not in ('lecture','task') or set(request.GET)!={'import_notice'} or len(request.GET.getlist('import_notice'))!=1:raise ValueError('Invalid announcement import')
            source=notice_preview(request.user,int(request.GET['import_notice']))
            if source['review_only']:raise Conflict('Correction or cancellation: review your existing academic record manually')
            if kind=='task':
                initial={'title':source['title'],'kind':source['suggested_kind'] if source['suggested_kind'] in ('assignment','test','exam') else 'assignment','due_at':source['suggested_deadline'] or ''}
            else:initial={'manual_course_title':source['title'],'manual_course_code':source['suggested_course_code'] or ''}
        editing=request.GET.get('edit'); row=own_snapshot(request.user,kind,editing) if editing and len(editing)<=100 else None
        if editing and (not row or row.get('review_required') or row.get('deleted') or row['revision']<=0):raise Conflict('Record changed or unavailable')
        course_page=None
        if kind in ('lecture','task'):
            try:course_page=list_records(request.user,'course')
            except PermissionError:pass
        course_labels={}
        if course_page is not None and kind=='lecture':
            from .academic_workspace_r141 import own_query
            from .academic_sync_r98 import snapshot
            ids={r.get('payload',{}).get('course_id') for r in page['records'] if r.get('payload',{}).get('course_id')}
            for c in own_query(request.user,'course').filter(record_id__in=ids,is_deleted=False):
                item=snapshot(c)
                if not item.get('review_required') and not item.get('deleted'):course_labels[item['id']]=item['payload']['code']+' — '+item['payload']['title']
        return _render_workspace(request,kind,rows=[_display(kind,r,course_labels) for r in page['records']],next_after=page['next'],edit=row,fields=_form_fields(kind,row['payload'] if row else initial),source_notice=source,course_rows=course_page['records'] if course_page else [],manual_only=getattr(settings,'CW_MANUAL_BACKUP_ONLY',False))
    except PermissionError:return HttpResponseForbidden('Academic feature unavailable. Check your account and current policies.')
    except QuotaExceeded as exc:return _render_workspace(request,kind,error=str(exc))
    except Conflict as exc:
        response=_render_workspace(request,kind,error=str(exc));response.status_code=409;return response
    except (ValueError,TypeError,KeyError,OverflowError):return HttpResponseBadRequest('Invalid academic information. Review the fields and reload.')


def _cgpa(request):
    fresh_user(request.user,'courses')
    # Same current course credits as Android after explicit metadata sync.
    from .academic_workspace_r141 import own_query
    from .academic_sync_r98 import snapshot
    rows=[snapshot(r) for r in own_query(request.user,'course').filter(is_deleted=False).order_by('pk')[:101]]
    courses=[r for r in rows[:100] if not r.get('review_required') and not r.get('deleted') and r['revision']>0]
    if request.method=='POST':
        if request.POST.get('phase')!='calculate':raise ValueError('Invalid calculation')
        grades={}
        for k in request.POST:
            if k.startswith('grade_') and request.POST[k]:
                if len(request.POST.getlist(k))!=1:raise ValueError('Duplicate grade')
                grades[k[6:]]=request.POST[k]
        scale=int(request.POST['scale']);previous=float(request.POST['previous']);units=int(request.POST['previous_units'])
        try:review=signing.loads(request.POST['course_witness'],salt='cw.cgpa.r141',max_age=1800)
        except signing.BadSignature:raise Conflict('Projection form expired; reload') from None
        if review['marker']!=_form_marker(request) or review['operation']!=request.POST['operation']:raise Conflict('Projection account or form changed')
        result=grade_projection(request.user,{'scale':scale,'previous':previous,'previous_units':units,'grades':grades,'operation':request.POST['operation']},expected=review['courses'])
        return _render_workspace(request,'cgpa',projection=result,scale=scale)
    operation=str(uuid.uuid4()); witness=signing.dumps({'marker':_form_marker(request),'operation':operation,'courses':{r['id']:[r['revision'],r['digest']] for r in courses}},salt='cw.cgpa.r141',compress=True)
    return _render_workspace(request,'cgpa',courses=courses,operation=operation,course_witness=witness,course_limit=len(rows)>100,grades=SCALES[5].keys())
