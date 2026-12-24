"""University league, read-only student views and MFA-reviewed owner publication."""
import json
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseForbidden
from django.shortcuts import redirect,render
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from cwic.models import University
from cwic.access056 import allowed
from .business_views_m09 import fresh,exact_int
from .owner_views056 import owner
from .campaign_views_r64 import ERRORS
from .group_d_views_r70 import account
from . import league_r105 as league, campaigns_r64 as svc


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
            if p['action']=='create':
                league.create(request.user,p['title'],p['period'],parse_datetime(p['starts_at']),parse_datetime(p['ends_at']),json.loads(p['rounds']),json.loads(p['universities']),p['evidence'])
            elif p['action']=='publish':
                league.publish(request.user,p['season'],exact_int(p['expected']),p['evidence'])
            else:raise ValueError('Unknown action')
            return redirect('cw_league_owner_r105')
        except ERRORS:notice='Operation rejected. Check season scope, verified evidence, dates, and current revision.'
    seasons=[]
    for row in svc.rows(league.KIND,limit=50):
        latest=svc.latest(league.PUBLIC,row.payload['identity'])
        seasons.append({'season':row,'publication':latest})
    return render(request,'accounts/league_owner_r105.html',{'notice':notice,'seasons':seasons,'universities':University.objects.order_by('name')[:500],'periods':league.rules.PERIODS})


@never_cache
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def student(request):
    from .remote_enforcement_m11_r36 import fresh_content_state
    if fresh_content_state(request.user,'connect') is None:
        return Response({'detail':'Verified campus access required'},status=403)
    try:
        offset=exact_int(request.query_params.get('offset','0'))
        league.rules.integer(offset,0,500)
        rows,next_offset=league.public_rows(5,offset)
    except ERRORS:return Response({'detail':'Invalid page'},status=400)
    if fresh_content_state(request.user,'connect') is None:return Response(status=403)
    return Response({'seasons':rows,'next_offset':next_offset})
