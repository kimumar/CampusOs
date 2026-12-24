"""A scoped, read-only import preview. The student must confirm the actual local academic record."""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .views import member, access
from .academic_scope052 import user_audience

def scoped_preview(user,pk,*,lock=False):
    """One preview projection for mobile and browser; no writes or implied consent."""
    if type(pk) is not int or not 0<pk<2**63:raise ValueError('Invalid announcement')
    from accounts.assessment_guard_r147 import active
    if active(user,protected_only=True):return None
    q=user_audience(user)
    if lock:q=q.select_for_update()
    a=q.filter(pk=pk).first()
    if not a:return None
    from .notice_rules055c import suggest, revision
    hints=suggest(a.title,a.body)
    rev=revision(notice_id=a.pk,title=a.title,body=a.body,course_id=a.course_id,university_id=a.university_id,unit_id=a.unit_id,faculty=a.faculty,level=a.level,expires_at=a.expires_at.isoformat())
    return {'announcement_id':a.pk,'revision':rev,'title':a.title,'source_text':a.body,
            'course_id':a.course_id,'deadline':None,**hints}

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def import_preview(request, pk):
    if not access(request,'connect') or not access(request,'connect_integration'):
        return Response(status=403)
    data=scoped_preview(request.user,pk)
    if data is None:return Response(status=404)
    from accounts.remote_enforcement_m11_r36 import fresh_content_state
    if fresh_content_state(request.user,'connect') is None or fresh_content_state(request.user,'connect_integration') is None:return Response(status=403)
    if not user_audience(request.user).filter(pk=pk).exists():return Response(status=404)
    response=Response(data);response['Cache-Control']='private, no-store';return response
