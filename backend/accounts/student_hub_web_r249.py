"""Read-only navigation over existing student services; no new persistence."""
from uuid import uuid4
from django.http import HttpResponseBadRequest, HttpResponseForbidden, JsonResponse, HttpResponseRedirect
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST
from .student_web_r133 import student_route, _render, _marker_valid
from .remote_enforcement_m11_r36 import fresh_content_state
from . import campaign_delivery_r65 as delivery
from .group_d_r70 import placements_enabled
from .campaign_views_r64 import ERRORS

# No client-supplied URL or placement selection. Each host maps to a single overview.
HOSTS = {'home':'home','hub':'student_hub','finance':'student_finance_overview',
         'career':'career_tools_overview','documents':'documents_overview',
         'planner':'personal_planner_overview','support':'student_support_overview','profile':'profile_overview','notifications':'notifications_centre'}
SECTIONS = {
    'finance':('Student Finance','Budgeting guidance and everyday utilities. No banking, transfers or student loans.', [('Everyday finance utilities','cw_student_material_section_r143',{'section':'worklife'}),('Review subscription','cw_billing',{}),('Referral rewards and withdrawal status','cw_student_referrals_r251',{})]),
    'career':('Career Tools','CV preparation and reviewed opportunities. Listings require Plus; Free previews remain available.', [('Quick CV Builder','cw_cv_builder',{}),('Gigs','cw_student_gigs_r133',{}),('Opportunities','cw_student_opportunities_r137',{})]),
    'documents':('My Documents','Use the existing private local academic library. The overview does not read any files.', [('Open My Documents','cw_student_materials_r143',{}),('Review study and revision materials','cw_student_material_section_r143',{'section':'study'})]),
    'planner':('Personal Planner','Personal organization utilities and separate academic planning. No changes are made here.', [('Everyday organization tools','cw_student_material_section_r143',{'section':'worklife'}),('Coordinate study commitments','cw_student_planning_r156',{}),('Manage your tasks','cw_student_academic_r141',{'kind':'task'}),('Review lecture timetable','cw_student_academic_r141',{'kind':'lecture'})]),
    'support':('Student Support','Private support and account guidance.', [('Chat Support','cw_student_support_r182',{}),('Account access guidance','cw_billing',{})]),
}

def eligible(user,host):
    return host in HOSTS and placements_enabled() and delivery.placement_context_allowed(user,HOSTS[host])


def overview_promotion(user,host):
    result={'placement_available':False,'promotion':None}
    if eligible(user,host):
        item=delivery.serve(user,HOSTS[host],str(uuid4()))
        if item and eligible(user,host):
            result.update(placement_available=True,promotion=item,placement_action_url=reverse('cw_overview_placement_r249',kwargs={'host':host}))
    return result


@student_route
@require_GET
def hub(request,section='hub'):
    if section not in SECTIONS and section!='hub':return HttpResponseBadRequest('Unknown student service.')
    if fresh_content_state(request.user,'account',rights=True) is None:return HttpResponseForbidden('Student services unavailable.')
    info={}
    if section!='hub':
        title,description,links=SECTIONS[section]
        info={'hub_title':title,'hub_description':description,'hub_links':[{'label':label,'url':reverse(name,kwargs=kwargs)} for label,name,kwargs in links]}
    return _render(request,screen='hub_r249',hub_section=section,**info,**overview_promotion(request.user,section))


@student_route
@require_GET
def profile(request):
    if fresh_content_state(request.user,'account',rights=True) is None:return HttpResponseForbidden('Account unavailable.')
    from .business_m09 import designated_ambassador
    return _render(request,screen='profile_r249',ambassador_designated=designated_ambassador(request.user),**overview_promotion(request.user,'profile'))


@student_route
@csrf_protect
@require_POST
def interaction(request,host):
    if not _marker_valid(request) or not eligible(request.user,host):return HttpResponseForbidden('Placement unavailable. Reopen the workspace.')
    user=request.user;placement=HOSTS[host];action=request.POST.get('action');token=request.POST.get('token')
    try:
        if action=='impression':delivery.view(user,token,placement=placement)
        elif action=='internal_impression':delivery.internal_interaction(user,token,placement,viewed=True)
        elif action=='internal_click':
            delivery.internal_interaction(user,token,placement,viewed=False)
            return redirect('cw_billing')
        elif action=='cta':return HttpResponseRedirect(delivery.cta(user,token,placement,request.POST.get('field')))
        elif action=='click':
            delivery.click(user,token,placement=placement)
            if host=='home':return redirect('cw_student_home_r133')
            if host=='profile':return redirect('cw_student_profile_r249')
            if host=='notifications':return redirect('cw_student_inbox_r251')
            if host=='hub':return redirect('cw_student_hub_r249')
            return redirect('cw_student_hub_section_r249',section=host)
        else:return HttpResponseBadRequest('Unknown placement action.')
    except ERRORS:return HttpResponseBadRequest('Placement unavailable. Reopen the workspace.')
    return JsonResponse({'recorded':True})
