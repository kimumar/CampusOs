"""Stateless authorized inbox snapshot. No per-user notification rows or read receipts."""
from .career_visibility056 import visible
from datetime import timedelta
from django.utils import timezone
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .views import member,access,circle_query
from .academic_scope052 import user_audience
from .models import CircleSession,OpportunityApplication

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def inbox(request):
    return inbox_data(request)

def inbox_data(request):
    if not access(request,'account'):return Response(status=403)
    from accounts.performance_m12_r12 import private_reports
    from accounts.remote_m11_r12 import permits_notification
    from accounts.remote_enforcement_m11_r36 import permits_feature_content
    now=timezone.now();rows=[];m=member(request.user)
    from accounts.remote_m11_r12 import current
    disabled=set(current()[1]['disabled_notifications'])
    if 'connect' not in disabled and permits_feature_content(request.user,'connect',now):
        for a in user_audience(request.user).order_by('-id').values('id','title','created_at','expires_at')[:100]:
            rows.append({'key':f"connect:{a['id']}",'kind':'connect','title':a['title'],'at':a['created_at'],'expires_at':a['expires_at'],'path':'connect/'})
    if 'circle' not in disabled and m and permits_feature_content(request.user,'circles',now):
        allowed=circle_query(m).filter(circlemembership__user=request.user).values('id')
        for s in CircleSession.objects.filter(circle_id__in=allowed,closed=False,ends_at__gt=now,starts_at__lte=now+timedelta(days=7)).order_by('starts_at').values('id','title','starts_at','ends_at','circle_id')[:50]:
            rows.append({'key':f"circle:{s['id']}",'kind':'circle','title':s['title'],'at':s['starts_at'],'expires_at':s['ends_at'],'path':f"circles/{s['circle_id']}/sessions/"})
    if 'opportunity' not in disabled and permits_feature_content(request.user,'opportunities',now):
        q=OpportunityApplication.objects.filter(user=request.user,status__in=['saved','preparing'],opportunity__in=visible(now,user=request.user),opportunity__deadline__gt=now,opportunity__deadline__lte=now+timedelta(days=7))
        for a in q.order_by('opportunity__deadline').values('opportunity_id','opportunity__title','opportunity__deadline')[:50]:
            rows.append({'key':f"opportunity:{a['opportunity_id']}",'kind':'opportunity','title':a['opportunity__title'],'at':a['opportunity__deadline'],'expires_at':a['opportunity__deadline'],'path':'opportunities/applications/'})
    from accounts.remote_enforcement_m11_r36 import pending_required
    from .access056 import decisions
    from accounts.business_m09 import designated_ambassador
    if designated_ambassador(request.user) and permits_notification('ambassador_report') and not decisions(request.user,now).get('maintenance_mode') and not pending_required(request.user,{'terms','privacy'}):
        for report in private_reports(request.user)[:3]:
            if report['created_at']+timedelta(days=7)<=now:continue
            rows.append({'key':f"ambassador_report:{report['revision']}",'kind':'ambassador_report','title':f"Weekly ambassador evidence: {report['week']}",'at':report['created_at'],'expires_at':report['created_at']+timedelta(days=7),'path':'ambassador-report/'})
    from accounts.owner_notice_r177 import visible as owner_notices
    # Service notices are inbox-only, never automatic marketing pushes.
    if not access(request,'account'):return Response(status=403)
    allowed_kinds={kind for kind,feature in (('connect','connect'),('circle','circles'),('opportunity','opportunities')) if access(request,feature) and permits_notification(kind)}
    fresh=request.user.__class__.objects.filter(pk=request.user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if fresh is None:return Response(status=403)
    if designated_ambassador(fresh) and permits_notification('ambassador_report') and not decisions(fresh).get('maintenance_mode') and not pending_required(fresh,{'terms','privacy'}):allowed_kinds.add('ambassador_report')
    rows=owner_notices(timezone.now())+[row for row in rows if row['kind'] in allowed_kinds]
    # Newest institutional notices + upcoming sessions/deadlines, bounded independently.
    response=Response({'generated_at':now,'results':rows});response['Cache-Control']='private, no-store';return response
