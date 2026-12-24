"""Read-only, scoped student discovery; no academic record uploads."""
from django.db.models import Case,When,Value,IntegerField,Q
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from .views import access,member,circle_query,page
from .ecosystem055n import private
from .models import AcademicCourse,CourseEnrollment,CircleMembership,UserBlock
from .student_rules056 import circle_reason

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def registry(request):
    return registry_projection(request)

def registry_projection(request):
    m=member(request.user)
    if not m or not access(request,'connect'):return private({},403)
    enrolled=CourseEnrollment.objects.filter(member=m,active=True,course__unit__university_id=m.unit.university_id).values('course_id')
    q=AcademicCourse.objects.filter(Q(pk__in=enrolled)|Q(unit_id=m.unit_id))
    try:rows,cursor=page(q,request)
    except ValueError:return private({},400)
    own=set(CourseEnrollment.objects.filter(member=m,active=True,course_id__in=[r.pk for r in rows]).values_list('course_id',flat=True))
    payload={'results':[{'id':r.pk,'title':r.title,'category':f'{r.code} · {r.session}','body':'Verified enrollment' if r.pk in own else 'Department catalogue — not an enrollment'} for r in rows], 'next_cursor':cursor,'notice':'Reviewed registry records only. Your personal courses and grades are not changed.'}
    if not access(request,'connect'):return private({},403)
    return private(payload)

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def recommended_circles(request):
    m=member(request.user)
    if not m or not access(request,'circles'):return private({},403)
    blocked=UserBlock.objects.filter(Q(user=request.user)|Q(blocked=request.user))
    q=circle_query(m).filter(private=False,creator__is_active=True,creator__email_verified=True).exclude(pk__in=CircleMembership.objects.filter(user=request.user).values('circle_id')).exclude(creator_id__in=blocked.filter(user=request.user).values('blocked_id')).exclude(creator_id__in=blocked.filter(blocked=request.user).values('user_id'))
    q=q.annotate(rank=Case(When(department_id=m.unit.department_id,university_id=m.unit.university_id,then=Value(0)),When(department_id=m.unit.department_id,then=Value(1)),When(university_id=m.unit.university_id,then=Value(2)),default=Value(3),output_field=IntegerField()))
    payload={'results':[{'id':c.pk,'title':c.title,'body':circle_reason(c.department_id,c.university_id,m.unit.department_id,m.unit.university_id)} for c in q.order_by('rank','-pk')[:30]],'notice':'Recommendations use verified department compatibility, not grades or private study records.'}
    if not access(request,'circles'):return private({},403)
    return private(payload)
