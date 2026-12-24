"""Bounded account data export; explicit allowlist excludes credentials and other users' data."""
import json
from django.core.serializers.json import DjangoJSONEncoder
from django.utils import timezone

from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from accounts.models import StudentProfile,SubscriptionPayment,SupportTicket,AcademicRecord,DashboardLayoutR86,AcademicUsageM24,AcademicOfflineGrantR99
from .models import AcademicMembership,PolicyAcceptance,GovernanceRequest,OpportunityApplication,CirclePersonalProgress,CircleCompletion,NotificationPreference

# Paginate each collection, never silently truncate. Only caller-owned records.
from campus_pulse.models import DailyProgress
COLLECTIONS={
    "academic_allowance_usage":(AcademicUsageM24,("feature","window_start","amount","created_at")),
    "academic_offline_grants":(AcademicOfflineGrantR99,("feature","window_start","amount","expires_at","reported_spent","entitlement_version","policy_revision")),
    "daily_aggregate_progress":(DailyProgress,("study_date","assigned","completed","deleted_r96","updated_at")),
    'dashboard_layout':(DashboardLayoutR86,('revision','layout','updated_at')),
    'profile':(StudentProfile,('preferred_name','institution_type','institution','selected_university_id','department','level','pulse_opt_in','updated_at')),
    'payments':(SubscriptionPayment,('plan','amount_ngn','external_reference','verified','verified_at','service_starts_at','service_ends_at','created_at')),
    'legacy_academic':(AcademicRecord,('kind','record_id','payload','modified_at','is_deleted')),
    'academic_brain_metadata':(AcademicRecord,('kind','record_id','payload','modified_at','server_revision','is_deleted')),
    'support':(SupportTicket,('category','message','created_at','is_resolved')),
    'membership':(AcademicMembership,('unit_id','level','verified','updated_at')),
    'policy_acceptance':(PolicyAcceptance,('document__key','document__version','accepted_at')),
    'rights_requests':(GovernanceRequest,('kind','detail','status','created_at','resolved_at','resolution','appeal_of_id')),
    'opportunity_applications':(OpportunityApplication,('opportunity_id','status','updated_at')),
    'study_progress':(CirclePersonalProgress,('objective_id','completed','updated_at')),
    'study_completions':(CircleCompletion,('session_id','recorded_at')),
    'notification_preferences':(NotificationPreference,('categories','remote_enabled','quiet_start_utc','quiet_end_utc','updated_at')),
}
from .models import OptionalConsent055n
COLLECTIONS['optional_consents']=(OptionalConsent055n,('document__key','document__version','granted','recorded_at'))
from .models import CourseEnrollment, MentorshipMilestone056, DomainEvent
# Export only the caller's own enrollment and learner progress; no counterpart identity.
COLLECTIONS['course_enrollments']=(CourseEnrollment,('course_id','active'))
COLLECTIONS['mentorship_progress']=(MentorshipMilestone056,('mentorship_id','completed','created_at','updated_at'))
OWNER_LOOKUPS={'course_enrollments':'member__user','mentorship_progress':'mentorship__learner'}
MAX_BYTES=512*1024
TIMED_EXPORT='competition_assessment_records'
TIMED_FIELDS={
    'timed_attempt':('campaign','identity','started_at','deadline'),
    'timed_result':('campaign','identity','answers','submitted_at'),
    'timed_appeal':('campaign','identity','reason'),
    'timed_appeal_review':('campaign','identity','reason'),
}

def timed_export(user,cursor):
    from accounts.campaigns_r64 import PREFIX
    rows=[];size=0;next_cursor=None
    kinds=[PREFIX+k for k in TIMED_FIELDS]
    for e in DomainEvent.objects.filter(kind__in=kinds,payload__entrant=str(user.pk),pk__gt=cursor).order_by('pk')[:51].iterator(chunk_size=1):
        kind=e.kind[len(PREFIX):];item={'id':e.pk,'kind':kind,'created_at':e.created_at,**{k:e.payload[k] for k in TIMED_FIELDS[kind] if k in e.payload}}
        n=len(json.dumps(item,cls=DjangoJSONEncoder,ensure_ascii=True).encode())
        if n>MAX_BYTES and not rows:return private_response({'detail':'Record exceeds export limit; request assisted export.'},status=413)
        if len(rows)>=50 or size+n>MAX_BYTES:next_cursor=rows[-1]['id'];break
        rows.append(item);size+=n
    return private_response({'collection':TIMED_EXPORT,'results':rows,'next_cursor':next_cursor})

def private_response(data=None,status=200):
    response=Response(data,status=status)
    response['Cache-Control']='private, no-store'
    return response

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def export_view(request):
    from accounts.remote_enforcement_m11_r36 import fresh_content_state
    if fresh_content_state(request.user,'account',rights=True) is None:return private_response(status=403)
    collection=request.query_params.get('collection')
    if collection is None:
        u=request.user
        response=Response({'account':{'id':str(u.pk),'email':u.email,'email_verified':u.email_verified,'joined':u.date_joined,'trial_started_at':u.trial_started_at,'trial_expires_at':u.trial_ends_at,'paid_until':u.paid_until,'complimentary_lifetime':u.complimentary_lifetime},'collections':sorted([*COLLECTIONS,TIMED_EXPORT]),'scope':'Account-owned allowlisted server records. Private phone records require manual backup; other retained security, audit and community records require a reviewed data-access request.'})
    else:
        if collection not in COLLECTIONS and collection!=TIMED_EXPORT:return private_response(status=400)
        raw=request.query_params.get('cursor','0')
        try:cursor=int(raw)
        except (TypeError,ValueError):return private_response(status=400)
        if not 0<=cursor<2**63:return private_response(status=400)
        if collection==TIMED_EXPORT:
            result=timed_export(request.user,cursor)
            return result if fresh_content_state(request.user,'account',rights=True) is not None else private_response(status=403)
        model,fields=COLLECTIONS[collection];rows=[];size=0;next_cursor=None
        query=model.objects.filter(**{OWNER_LOOKUPS.get(collection,'user'):request.user,'pk__gt':cursor})
        if collection=='legacy_academic':query=query.exclude(kind='brain_state')
        if collection=='academic_brain_metadata':query=query.filter(kind='brain_state')
        for item in query.order_by('pk').values('id',*fields)[:51].iterator(chunk_size=1):
            if collection in ('legacy_academic','academic_brain_metadata'):
                from accounts.recovery_rules056 import legacy_record
                try:projection=legacy_record(item['kind'],item['record_id'],item['payload'],item['is_deleted'],item['modified_at'])
                except ValueError:return private_response({'detail':'Legacy record requires assisted export.'},status=409)
                item['payload']=projection['payload'];item['is_deleted']=projection['deleted']
            n=len(json.dumps(item,cls=DjangoJSONEncoder,ensure_ascii=True).encode())
            if n>MAX_BYTES and not rows:return private_response({'detail':'Individual record exceeds self-service export limit; request assisted export.'},status=413)
            if len(rows)>=50 or size+n>MAX_BYTES:
                next_cursor=rows[-1]['id'];break
            rows.append(item);size+=n
        response=Response({'collection':collection,'results':rows,'next_cursor':next_cursor})
    if fresh_content_state(request.user,'account',rights=True) is None:return private_response(status=403)
    response['Cache-Control']='private, no-store';return response
