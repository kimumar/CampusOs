"""Opt-in, scoped FCM wake signals; no title/body/ID/profile in provider payload.
FCM credentials are deployment configuration, never bundled. Delivery is best effort;
client inbox sync remains authoritative. No persistent per-recipient inbox.
"""
import json,os,re,time,urllib.request,urllib.error,urllib.parse
from .career_visibility056 import visible
from datetime import timedelta
import jwt
from django.core.cache import cache
from django.db import transaction,IntegrityError
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import PushEndpoint,PushCursor,TrustedSession,DomainEvent,Announcement,AcademicMembership,CourseEnrollment,CircleSession,CircleMembership,DepartmentCompatibility,OpportunityApplication,Opportunity

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):return None

def post(url,body,headers):
    from .source_admission_r97 import source_admission
    from .bounded_read_r97 import bounded_read
    from .optional_transport_r123 import BoundedHTTPSHandler,reserve_request
    host=urllib.parse.urlsplit(url).hostname
    if host not in ('oauth2.googleapis.com','fcm.googleapis.com') or not url.startswith('https://'+host+'/'):raise ValueError('Invalid push destination')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),BoundedHTTPSHandler())
    req=urllib.request.Request(url,data=body,headers=headers,method='POST')
    with source_admission(host,check_budget=False,resource_lane=None) as check:
        reserve_request(check,req)
        try:
            with opener.open(req,timeout=6) as r:
                return json.loads(bounded_read(r,65536,check,deadline_seconds=12))
        except urllib.error.HTTPError as e:
            try:e.cw_error=json.loads(bounded_read(e,65536,check,deadline_seconds=12))
            finally:e.close()
            raise

def configured():return bool(os.environ.get('CW_FCM_SERVICE_ACCOUNT_FILE') and os.environ.get('CW_FCM_PROJECT_ID'))

def credentials():
    path=os.environ['CW_FCM_SERVICE_ACCOUNT_FILE'];project=os.environ['CW_FCM_PROJECT_ID']
    if not re.fullmatch(r'[a-z][a-z0-9-]{4,62}',project):raise ValueError('Invalid FCM project')
    with open(path,'rb') as f:raw=f.read(65537)
    if len(raw)>65536:raise ValueError('Invalid FCM credentials')
    data=json.loads(raw);email=data['client_email']
    if data.get('type')!='service_account' or not isinstance(email,str) or not email.endswith('.gserviceaccount.com'):raise ValueError('Invalid FCM service account')
    key='cwic:fcm:access:'+project
    access=cache.get(key)
    if not access:
        now=int(time.time());claims={'iss':email,'scope':'https://www.googleapis.com/auth/firebase.messaging','aud':'https://oauth2.googleapis.com/token','iat':now,'exp':now+3600}
        assertion=jwt.encode(claims,data['private_key'],algorithm='RS256')
        response=post('https://oauth2.googleapis.com/token',urllib.parse.urlencode({'grant_type':'urn:ietf:params:oauth:grant-type:jwt-bearer','assertion':assertion}).encode(),{'Content-Type':'application/x-www-form-urlencoded'})
        access=response['access_token'];expires=int(response['expires_in'])
        if not isinstance(access,str) or not 60<expires<=3600:raise ValueError('Invalid FCM access token')
        cache.set(key,access,min(3300,expires-60))
    return project,access

def send(fid,project,access):
    # Generic, account-independent wording only, including on a locked screen.
    message={'message':{'fid':fid,'notification':{'title':'Campus Walk','body':'Open Campus Walk to refresh your updates.'},'data':{'action':'refresh_inbox'},'android':{'collapse_key':'cw_refresh','ttl':'900s','priority':'normal'},'apns':{'headers':{'apns-collapse-id':'cw_refresh','apns-expiration':str(int(time.time())+900)}}}}
    try:post(f'https://fcm.googleapis.com/v1/projects/{project}/messages:send',json.dumps(message,separators=(',',':')).encode(),{'Content-Type':'application/json','Authorization':'Bearer '+access})
    except urllib.error.HTTPError as e:
        try:details=e.cw_error.get('error',{}).get('details',[])
        except Exception:details=[]
        if e.code==404 and any(d.get('errorCode')=='UNREGISTERED' for d in details if isinstance(d,dict)):return False
        raise
    return True

@api_view(['POST','DELETE'])
@permission_classes([IsAuthenticated])
def registration(request):
    if request.method=='POST' and not configured():return Response(status=503)
    sid=request.auth.get('cw_sid') if request.auth else None
    if not sid or not request.user.email_verified:return Response(status=403)
    with transaction.atomic():
        session=TrustedSession.objects.select_for_update().filter(pk=sid,user=request.user,revoked_at__isnull=True,expires_at__gt=timezone.now(),device__revoked_at__isnull=True).first()
        if not session:return Response(status=403)
        if request.method=='DELETE':PushEndpoint.objects.filter(session=session).delete();return Response(status=204)
        token=request.data.get('fid') if hasattr(request.data,'get') else None
        if not isinstance(token,str) or not re.fullmatch(r'[A-Za-z0-9_-]{22}',token):return Response(status=400)
        # The existing token column stores an FID (no 054 installation occurred).
        # Reject FIDs bound to another active account; transfer only from revoked session.
        old=PushEndpoint.objects.select_for_update().filter(token=token).exclude(session=session).first()
        if old:
            if old.session.revoked_at is None and old.session.expires_at>timezone.now() and old.session.device.revoked_at is None:return Response(status=409)
            old.delete()
        try:
            with transaction.atomic():PushEndpoint.objects.update_or_create(session=session,defaults={'token':token,'active':True})
        except IntegrityError:return Response(status=409)
    return Response({'enabled':True})

def targets(event,now):
    memberships=AcademicMembership.objects.filter(verified=True,user__is_active=True,user__email_verified=True)
    if event.kind=='connect.announcement.published':
        a=Announcement.objects.filter(pk=event.payload.get('announcement_id'),withdrawn=False,expires_at__gt=now).first()
        if not a:return memberships.none().values('user_id')
        if not a.unit_id or not a.level or a.faculty or a.course_id:return memberships.none().values('user_id')
        if a.unit.university_id!=a.university_id:return memberships.none().values('user_id')
        from .academic_scope052 import recipient_ids
        return recipient_ids(a)
    if event.kind=='circle.session.scheduled':
        s=CircleSession.objects.select_related('circle').filter(pk=event.payload.get('session_id'),closed=False,ends_at__gt=now,circle__active=True).first()
        if not s:return memberships.none().values('user_id')
        c=s.circle;deps={c.department_id}
        for a,b in DepartmentCompatibility.objects.filter(approved=True).filter(Q(first_id=c.department_id)|Q(second_id=c.department_id)).values_list('first_id','second_id'):deps.add(b if a==c.department_id else a)
        memberships=memberships.filter(unit__department_id__in=deps,user_id__in=CircleMembership.objects.filter(circle=c).values('user_id'))
        if c.university_id:memberships=memberships.filter(unit__university_id=c.university_id)
        # Student premium is additionally checked on each bounded recipient before sending.
        return memberships.values('user_id')
    if event.kind=='opportunity.deadline.approaching':
        item=visible(now).filter(pk=event.payload.get('opportunity_id'),deadline__gt=now,deadline__lte=now+timedelta(days=7)).first()
        if not item:return memberships.none().values('user_id')
        if event.payload.get('deadline') is not None and event.payload['deadline']!=item.deadline.isoformat():return OpportunityApplication.objects.none().values('user_id')
        recipients=OpportunityApplication.objects.filter(opportunity=item,status__in=['saved','preparing'],user__is_active=True,user__email_verified=True)
        if item.target_institutions.exists():
            from accounts.models import StudentProfile
            from .canonical_registry_r177 import equivalence
            ids=set().union(*(equivalence(pk) for pk in item.target_institutions.values_list('pk',flat=True)))
            recipients=recipients.filter(user_id__in=StudentProfile.objects.filter(selected_university_id__in=ids).values('user_id'))
        return recipients.values('user_id')
    return memberships.none().values('user_id')

def deliver(limit=20):
    if not configured():return {'configured':False}
    if type(limit) is not int or not 1<=limit<=50:raise ValueError('Invalid push batch')
    from accounts.optional_cost_r98 import require_optional_budget
    from accounts.provider_credit_r94 import reserve
    require_optional_budget()
    now=timezone.now();project=access=None;state,_=PushCursor.objects.get_or_create(pk=1)
    # One event cursor, no per-student events. Older notices recover via inbox sync.
    from .event_rules056 import NOTIFICATION_SIGNALS,notification_signal
    events=DomainEvent.objects.filter(kind__in=NOTIFICATION_SIGNALS,created_at__gt=now-timedelta(hours=2),pk__gte=max(1,state.event_id)).order_by('pk')
    result={'configured':True,'sent':0,'coalesced':0,'invalid':0,'events':0};remaining=limit
    for event in events[:10]:
        signal=notification_signal(event.kind,event.version,event.payload)
        if signal is None:
            state.event_id=event.pk+1;state.endpoint_id=0;state.save(update_fields=['event_id','endpoint_id'])
            continue
        feature,category,_=signal
        from accounts.remote_m11_r12 import permits_notification
        if not permits_notification(category):
            state.event_id=event.pk+1;state.endpoint_id=0;state.save(update_fields=['event_id','endpoint_id']);continue
        start=state.endpoint_id if event.pk==state.event_id else 0
        q=PushEndpoint.objects.filter(active=True,pk__gt=start,session__user_id__in=targets(event,now),session__revoked_at__isnull=True,session__expires_at__gt=now,session__device__revoked_at__isnull=True).select_related('session__user').order_by('pk')
        rows=list(q[:remaining+1]);state.event_id=event.pk;state.endpoint_id=start;state.save(update_fields=['event_id','endpoint_id'])
        from .models import NotificationPreference
        from .completion055 import preference_dict
        from .notification_rules055 import permits
        from datetime import timezone as dt_timezone
        pref={p.user_id:p for p in NotificationPreference.objects.filter(user_id__in=[e.session.user_id for e in rows[:remaining]])}
        utc=now.astimezone(dt_timezone.utc);minute=utc.hour*60+utc.minute
        from accounts.remote_enforcement_m11_r36 import fresh_content_state
        for endpoint in rows[:remaining]:
            if fresh_content_state(endpoint.session.user,feature) is None:result['coalesced']+=1
            elif not permits_notification(category) or not permits(preference_dict(pref.get(endpoint.session.user_id)), category,minute):result['coalesced']+=1
            elif endpoint.last_sent_at and endpoint.last_sent_at>now-timedelta(minutes=15):result['coalesced']+=1
            else:
                from accounts.worker_run056y import checkpoint
                checkpoint()
                reserve('fcm_wake')
                if access is None:project,access=credentials()
                # Persist consumption before external delivery. A lost response must
                # not cause this same wake signal to be blindly sent again. Inbox
                # sync remains authoritative if a best-effort wake is missed.
                state.endpoint_id=endpoint.pk;state.save(update_fields=['event_id','endpoint_id'])
                checkpoint()
                dispatch_now=timezone.now()
                fresh_endpoint=PushEndpoint.objects.filter(pk=endpoint.pk,active=True,session__user_id__in=targets(event,dispatch_now),session__revoked_at__isnull=True,session__expires_at__gt=dispatch_now,session__device__revoked_at__isnull=True).select_related('session__user').first()
                fresh_pref=NotificationPreference.objects.filter(user_id=endpoint.session.user_id).first()
                minute_now=dispatch_now.astimezone(dt_timezone.utc).hour*60+dispatch_now.astimezone(dt_timezone.utc).minute
                if not fresh_endpoint or fresh_content_state(fresh_endpoint.session.user,feature) is None or not permits_notification(category) or not permits(preference_dict(fresh_pref),category,minute_now):result['coalesced']+=1
                elif send(fresh_endpoint.token,project,access):PushEndpoint.objects.filter(pk=endpoint.pk).update(last_sent_at=dispatch_now);result['sent']+=1
                else:PushEndpoint.objects.filter(pk=endpoint.pk).update(active=False);result['invalid']+=1
            state.endpoint_id=endpoint.pk;state.save(update_fields=['event_id','endpoint_id'])
        remaining-=min(remaining,len(rows));result['events']+=1
        if len(rows)>0 and remaining==0:return result
        state.event_id=event.pk+1;state.endpoint_id=0;state.save(update_fields=['event_id','endpoint_id'])
    return result
