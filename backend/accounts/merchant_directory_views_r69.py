from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseForbidden
from django.shortcuts import render,redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from cwic.access056 import allowed
from cwic.models import University
from .remote_enforcement_m11_r36 import pending_required
from .owner_views056 import owner
from .business_views_m09 import fresh,exact_int
from .campaign_views_r64 import ERRORS
from . import campaigns_r64 as svc
from . import merchant_directory_r69 as directory


@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def control(request):
    if not owner(request):return HttpResponseForbidden()
    notice=''
    if request.method=='POST':
        if not fresh(request):return HttpResponseForbidden('Fresh owner MFA required.')
        p=request.POST
        try:
            if p.get('consent')!='yes':raise ValueError('Public listing approval required')
            directory.publish(request.user,p['identity'],exact_int(p['expected']),exact_int(p['partner_revision']),p['description'],p['location'],p['contact'],exact_int(p['university']) if p.get('university') else None,p.get('enabled')=='yes',p['evidence'])
            return redirect('cw_owner_directory_r69')
        except ERRORS:notice='Listing rejected. Check current partner verification, consent and revision.'
    return render(request,'accounts/merchant_directory_r69.html',{'notice':notice,'universities':University.objects.order_by('name'),'partners':[{'partner':p,'listing':svc.latest('directory',p.payload['identity'])} for p in svc.rows('partner',limit=200) if p.payload['state']=='approved']})


def permitted(user):
    from .remote_enforcement_m11_r36 import fresh_content_state
    return fresh_content_state(user,'connect') is not None


@never_cache
@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def student(request):
    from .commercial_availability_m27c import enabled
    if not enabled('student_deals') or not permitted(request.user):return Response({'detail':'Student Deals unavailable.'},status=403)
    if request.method=='GET':
        from .group_d_r70 import offers
        payload={'merchants':directory.directory(request.user),'offers':offers(request.user)}
        if not enabled('student_deals') or not permitted(request.user):return Response(status=403)
        return Response(payload)
    if request.data.get('action')!='view_deals':return Response({'detail':'Unknown action.'},status=400)
    # Only an explicit feature entry may request a paid placement. The original C
    # service enforces verified funding, targeting, frequency and Plus exclusions.
    if not getattr(settings,'CW_GROUP_D_PAID_PLACEMENTS_ENABLED',False):
        return Response({'promotion':None})
    from .group_d_r70 import placements_enabled
    if not placements_enabled():return Response({'promotion':None})
    from .campaign_delivery_r65 import serve
    from .placement_rules_m27b import visit_id
    try:return Response({'promotion':serve(request.user,'student_deals',visit_id(request.data.get('visit')))})
    except (ValueError,PermissionError):return Response({'promotion':None})
