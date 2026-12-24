from .career_visibility056 import visible
import secrets,hashlib
from datetime import timedelta
from django.db import transaction
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.db.models import Q
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import AcademicMembership,CircleInvitation,CircleMembership,Opportunity,OpportunityApplication,UserBlock
from .views import access,member,circle_query,page
from .collaboration import get_circle

def digest(token):return hashlib.sha256(token.encode('ascii')).hexdigest()
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def invite(request,pk):
    return invite_data(request,pk)


def invite_data(request,pk):
    from accounts.remote_m11_r12 import current
    if not current()[1]['community_writes_enabled']:return Response({'detail':'New community content is temporarily paused.'},status=503)
    if not hasattr(request.data,'get'):return Response(status=400)
    with transaction.atomic():
        circle=get_circle(request,pk,lock=True)
        if not circle or circle.creator_id!=request.user.pk:return Response(status=404)
        try:m=AcademicMembership.objects.select_related('unit','user').filter(user_id=request.data.get('account_id'),verified=True,user__is_active=True,user__email_verified=True).first()
        except (ValueError,ValidationError,TypeError):return Response(status=400)
        if not m or not m.user.is_active or not m.user.email_verified or not circle_query(m,include_private=True).filter(pk=pk).exists():return Response(status=404)
        if UserBlock.objects.filter(Q(user=request.user,blocked=m.user)|Q(user=m.user,blocked=request.user)).exists():return Response(status=404)
        if CircleInvitation.objects.filter(circle=circle,expires_at__gt=timezone.now(),used_at__isnull=True).count()>=50:return Response(status=429)
        token=secrets.token_urlsafe(32);CircleInvitation.objects.create(circle=circle,invited=m.user,digest=digest(token),expires_at=timezone.now()+timedelta(days=3))
        if not get_circle(request,pk,lock=True):
            transaction.set_rollback(True);return Response(status=403)
    response=Response({'invite_token':token,'expires_in_hours':72},status=201);response['Cache-Control']='private, no-store';return response

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def join_invite(request):
    return join_invite_data(request)


def join_invite_data(request):
    from accounts.remote_m11_r12 import current as remote_controls
    from .class_rules_r182 import token_digest
    if not remote_controls()[1]['community_writes_enabled']:return Response(status=503)
    m=member(request.user)
    if not m or not access(request,'circles'):return Response(status=403)
    if not hasattr(request.data,'get') or set(request.data)!= {'token'}:return Response(status=400)
    token=request.data.get('token')
    try:hashed=token_digest(token)
    except ValueError:return Response(status=400)
    with transaction.atomic():
        locked=request.user.__class__.objects.select_for_update().filter(pk=request.user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
        from accounts.remote_enforcement_m11_r36 import permits_feature_content
        if locked is None or not permits_feature_content(locked,'circles',timezone.now()) or not access(request,'circles'):return Response(status=403)
        current=AcademicMembership.objects.select_for_update().filter(pk=m.pk,verified=True,unit_id=m.unit_id).first()
        if not current:return Response(status=403)
        invite=CircleInvitation.objects.select_for_update().filter(digest=hashed,invited=request.user,used_at__isnull=True,expires_at__gt=timezone.now()).first()
        if not invite or not circle_query(current,include_private=True).filter(pk=invite.circle_id).exists():return Response(status=404)
        if UserBlock.objects.filter(Q(user=request.user,blocked_id=invite.circle.creator_id)|Q(user_id=invite.circle.creator_id,blocked=request.user)).exists():return Response(status=404)
        # The invite issuer must still be the eligible creator and a member.
        creator=invite.circle.creator
        if not creator.is_active or not creator.email_verified or creator.is_staff or creator.is_superuser:return Response(status=404)
        creator_member=member(creator)
        from accounts.remote_enforcement_m11_r36 import permits_feature_content
        if not creator_member or not permits_feature_content(creator,'circles') or not circle_query(creator_member).filter(pk=invite.circle_id,circlemembership__user=creator).exists():return Response(status=404)
        CircleMembership.objects.get_or_create(circle_id=invite.circle_id,user=request.user)
        invite.used_at=timezone.now();invite.save(update_fields=['used_at'])
        if not access(request,'circles'):
            transaction.set_rollback(True);return Response(status=403)
    return Response({'joined':True,'circle_id':invite.circle_id})

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def applications(request):
    return application_data(request)


def application_data(request):
    from .views import opportunity_access, opportunity_private
    if not opportunity_access(request):return opportunity_private(status=403)
    if request.method=='POST':
        if not hasattr(request.data,'get'):return opportunity_private(status=400)
        pk=request.data.get('id');state=request.data.get('status');preserve=request.data.get('preserve_existing',False)
        if type(preserve) is not bool or (preserve and state!='saved'):return opportunity_private(status=400)
        if type(pk) is not int or not 0<pk<2**63 or not isinstance(state,str) or state not in {'saved','preparing','applied','accepted','rejected','withdrawn'}:return opportunity_private(status=400)
        with transaction.atomic():
            from accounts.remote_enforcement_m11_r36 import permits_feature_content
            locked=request.user.__class__.objects.select_for_update().get(pk=request.user.pk)
            if not permits_feature_content(locked,'opportunities',timezone.now()):return opportunity_private(status=403)
            q=OpportunityApplication.objects.filter(user=request.user,opportunity_id=pk)
            if not q.exists() and not visible(user=request.user).filter(pk=pk).exists():return opportunity_private(status=404)
            if preserve:
                row,_=OpportunityApplication.objects.get_or_create(user=request.user,opportunity_id=pk,defaults={'status':state})
            else:
                row,_=OpportunityApplication.objects.update_or_create(user=request.user,opportunity_id=pk,defaults={'status':state})
            if not opportunity_access(request):
                transaction.set_rollback(True);return opportunity_private(status=403)
        return opportunity_private({'saved':True,'status':row.status})
    try:rows,cursor=page(OpportunityApplication.objects.filter(user=request.user).select_related('opportunity'),request)
    except ValueError:return opportunity_private(status=400)
    available=set(visible(user=request.user).filter(pk__in=[r.opportunity_id for r in rows]).values_list('pk',flat=True))
    if not opportunity_access(request):return opportunity_private(status=403)
    return opportunity_private({'results':[{'id':r.opportunity_id,'title':r.opportunity.title,'status':r.status,'deadline':r.opportunity.deadline,'published':r.opportunity_id in available} for r in rows],'next_cursor':cursor})
