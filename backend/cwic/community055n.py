import hashlib,secrets,uuid
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_protect
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from .models import (RepresentativeInvite055n,PublishingGrant,AcademicMembership,CourseEnrollment,CircleMembership,UserBlock,Mentorship055n)
from .academic_scope052 import grant_scope
from .views import access,member,circle_query
from .collaboration import get_circle
from .ecosystem055n import private
from .community_rules055n import mentorship_transition
from .services import record_event

# Invite only an existing, exact, owner-configured inactive grant. No permission inheritance.
def scope_matches(grant,m):
    try:scope=grant_scope(grant)
    except ValueError:return False
    if scope['university_id']!=m.unit.university_id:return False
    if 'faculty' in scope and scope['faculty']!=m.unit.faculty:return False
    if 'unit_id' in scope and scope['unit_id']!=m.unit_id:return False
    if scope.get('level') and scope['level']!=m.level:return False
    if 'course_id' in scope and not CourseEnrollment.objects.filter(member=m,course_id=scope['course_id'],active=True).exists():return False
    return True

@transaction.atomic
def issue(actor,grant_id):
    if not actor.is_active or not actor.is_superuser:raise ValueError('Owner required')
    raise ValueError('Representative activation requires direct reviewed owner authorization; legacy tokens are retired')

@staff_member_required(login_url='/admin/login/')
@require_http_methods(['GET','POST'])
@csrf_protect
def owner_invite(request):
    if not request.user.is_superuser:return HttpResponseForbidden()
    token=None;error=None
    if request.method=='POST':
        from .owner_mfa055d import verified
        from .models import OwnerMFA
        import time
        if not verified(request,OwnerMFA.objects.filter(user=request.user).first()) or time.time()-request.session['cw_owner_mfa']['at']>300:return HttpResponseForbidden('Recent owner MFA required')
        try:
            grant_id=int(request.POST['grant'])
            if request.POST.get('action')=='cancel':
                with transaction.atomic():
                    from .owner_mfa055d import locked_owner_write
                    if not locked_owner_write(request):return HttpResponseForbidden('Owner authorization changed.')
                    grant=PublishingGrant.objects.select_for_update().filter(pk=grant_id,active=False).first()
                    if not grant:raise ValueError('Inactive grant required')
                    RepresentativeInvite055n.objects.filter(grant=grant,used_at__isnull=True).update(expires_at=timezone.now())
                    record_event(key='rep-invite-cancel:'+uuid.uuid4().hex,kind='academic.representative.invite_cancelled',payload={'grant_id':grant.pk,'actor':str(request.user.pk)})
            else:token=issue(request.user,grant_id)
        except (KeyError,ValueError):error='Grant unavailable or scope not verified.'
    response=render(request,'cwic/invite055n.html',{'token':token,'error':error,'grants':PublishingGrant.objects.filter(kind='class',active=False,expires_at__gt=timezone.now()).select_related('university','unit','course').order_by('pk')[:100]});response['Cache-Control']='private, no-store';return response

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def claim(request):
    # Historical tokens cannot grant publishing privileges. Group joining is a separate later workflow.
    return private({'detail':'Use owner-reviewed representative authorization.'},403)

def compatible_member(circle,user):
    m=member(user)
    from .access056 import allowed
    return bool(m and allowed(user,'circles',timezone.now()) and circle_query(m).filter(pk=circle.pk,circlemembership__user=user).exists())

def mutually_unblocked(a,b):
    return not UserBlock.objects.filter(Q(user=a,blocked=b)|Q(user=b,blocked=a)).exists()

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def mentorship(request,pk):
    with transaction.atomic():
        circle=get_circle(request,pk,lock=request.method=='POST')
        if not circle:return private({},404)
        q=Mentorship055n.objects.filter(circle=circle).filter(Q(learner=request.user)|Q(mentor=request.user)).select_related('mentor','learner')
        if request.method=='POST':
            if not hasattr(request.data,'get'):return private({},400)
            action=request.data.get('action')
            if action=='request':
                from accounts.remote_m11_r12 import current
                if not current()[1]['community_writes_enabled']:return private({'detail':'New community content is temporarily paused.'},503)
                target=request.data.get('account_id');objective=request.data.get('objective')
                try:uid=uuid.UUID(target) if isinstance(target,str) else None
                except ValueError:uid=None
                if not uid or uid==request.user.pk or not isinstance(objective,str) or not 1<=len(objective.strip())<=160:return private({},400)
                other=get_user_model().objects.filter(pk=uid,is_active=True,email_verified=True).first()
                if not other or not compatible_member(circle,other) or not mutually_unblocked(request.user,other):return private({},404)
                if q.filter(learner=request.user,status__in=['requested','accepted']).count()>=10:return private({},429)
                row,created=Mentorship055n.objects.get_or_create(circle=circle,learner=request.user,mentor=other,status__in=['requested','accepted'],defaults={'objective':objective.strip(),'status':'requested'})
                if not get_circle(request,pk,lock=True):
                    transaction.set_rollback(True);return private({},403)
                return private({'id':row.pk,'status':row.status},201 if created else 200)
            pid=request.data.get('id')
            if type(pid) is not int or not 0<pid<2**63:return private({},400)
            row=q.select_for_update().filter(pk=pid).first()
            if not row:return private({},404)
            other=row.mentor if row.learner_id==request.user.pk else row.learner
            if action!='close' and (not compatible_member(circle,other) or not mutually_unblocked(request.user,other)):return private({},404)
            try:row.status=mentorship_transition(row.status,'learner' if row.learner_id==request.user.pk else 'mentor',action)
            except ValueError:return private({},409)
            row.save(update_fields=['status','updated_at'])
            if not get_circle(request,pk,lock=True):
                transaction.set_rollback(True);return private({},403)
            return private({'status':row.status})
        results=[]
        for row in q.order_by('-pk')[:50]:
            other=row.mentor if row.learner_id==request.user.pk else row.learner
            if compatible_member(circle,other) and mutually_unblocked(request.user,other):results.append({'id':row.pk,'title':row.objective,'status':row.status,'role':'learner' if row.learner_id==request.user.pk else 'mentor'})
        if not get_circle(request,pk):return private({},404)
        return private({'results':results})

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def milestones056(request,pk,mid):
    """Only current accepted participants; learner self-reports completion.
    No inferred achievement, grade access or public visibility.
    """
    from .models import MentorshipMilestone056
    with transaction.atomic():
        circle=get_circle(request,pk,lock=request.method=='POST')
        if not circle:return private({},404)
        q=Mentorship055n.objects.filter(circle=circle,pk=mid,status='accepted').filter(Q(learner=request.user)|Q(mentor=request.user))
        row=(q.select_for_update() if request.method=='POST' else q).select_related('learner','mentor').first()
        if not row:return private({},404)
        other=row.mentor if row.learner_id==request.user.pk else row.learner
        if not compatible_member(circle,other) or not mutually_unblocked(request.user,other):return private({},404)
        milestones=MentorshipMilestone056.objects.filter(mentorship=row)
        learner=row.learner_id==request.user.pk
        if request.method=='GET':
            payload={'results':[dict(r,can_complete=learner) for r in milestones.order_by('pk').values('id','title','completed')[:30]],'notice':'Completion is self-reported by the learner; it is not a grade or proof of mastery.'}
            if not get_circle(request,pk):return private({},404)
            return private(payload)
        data=request.data
        if not hasattr(data,'get'):return private({},400)
        if 'id' in data:
            if not learner:return private({},403)
            ident=data.get('id');done=data.get('completed')
            if type(ident) is not int or not 0<ident<2**63 or type(done) is not bool:return private({},400)
            item=milestones.select_for_update().filter(pk=ident).first()
            if not item:return private({},404)
            item.completed=done;item.save(update_fields=['completed','updated_at'])
            if not get_circle(request,pk,lock=True):
                transaction.set_rollback(True);return private({},403)
            return private({'id':item.pk,'completed':item.completed})
        from accounts.remote_m11_r12 import current
        if not current()[1]['community_writes_enabled']:return private({'detail':'New community content is temporarily paused.'},503)
        title=data.get('title')
        if not isinstance(title,str) or not 1<=len(title.strip())<=160:return private({},400)
        if milestones.filter(title=title.strip()).exists():return private({},409)
        if milestones.count()>=30:return private({},429)
        item=MentorshipMilestone056.objects.create(mentorship=row,title=title.strip())
        if not get_circle(request,pk,lock=True):
            transaction.set_rollback(True);return private({},403)
        return private({'id':item.pk},201)
