"""Explicitly approved, institution-scoped acquisition campaigns.
Never modifies student referral attribution, publishing privileges or payments.
"""
import re
import secrets
import time
from datetime import timedelta
from django.conf import settings
from django.core.exceptions import ValidationError,ObjectDoesNotExist
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction,DatabaseError
from django.db.models import Count, Q
from django.http import HttpResponseForbidden
from django.shortcuts import render,redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from cwic.access056 import allowed
from cwic.models import AcademicMembership, RepresentativeGrant, OwnerMFA
from cwic.owner_mfa055d import verified
from .models import GrowthCampaignM03 as Campaign, GrowthCampaignAttributionM03 as Attribution, StudentUser


def eligible(campaign, now):
    if not campaign.promoter_id or not campaign.promoter.is_active or not campaign.promoter.email_verified or campaign.promoter.is_staff:
        return False
    if not AcademicMembership.objects.filter(user_id=campaign.promoter_id,verified=True,unit_id=campaign.unit_id,level=campaign.level).exists():return False
    if campaign.role=='representative':
        from cwic.rep_authority_r178 import reviewed_roles
        from cwic.rep_rules_r178 import eligible_grants
        rows=reviewed_roles(campaign.unit_id,campaign.level,now)
        eligible=eligible_grants(rows)
        return any(pk in eligible and uid==campaign.promoter_id for pk,uid,_ in rows)
    return campaign.role=='ambassador'


def live_campaign(code, now, *, lock=False):
    if not isinstance(code,str) or not re.fullmatch(r'[0-9a-f]{32}',code):return None
    q=Campaign.objects.filter(code=code,state='active',accepted_at__isnull=False,expires_at__gt=now)
    if lock:q=q.select_for_update()
    row=q.first()
    return row if row and eligible(row,now) else None


def remember_campaign(request):
    if request.user.is_authenticated or request.session.get('cw_growth_campaign'):return
    code=request.GET.get('campaign','')
    if live_campaign(code,timezone.now()):request.session['cw_growth_campaign']=code


def attribute_campaign(request,user):
    # Caller is the existing atomic registration transaction. No campaign may
    # replace ordinary/partner referral attribution or issue any entitlement.
    code=request.session.get('cw_growth_campaign','')
    row=live_campaign(code,timezone.now(),lock=True)
    if row and row.promoter_id!=user.pk:Attribution.objects.get_or_create(user=user,defaults={'campaign':row})


def student_campaigns(user,now):
    rows=Campaign.objects.filter(promoter=user).order_by('-pk')[:30]
    return [{'id':r.pk,'title':r.title,'role':r.role,'state':'expired' if r.expires_at<=now else r.state,
             'can_accept':r.state=='pending' and r.expires_at>now and eligible(r,now),
             'expires_at':r.expires_at.isoformat()} for r in rows]


def student_campaign_action(user,action,pk,now):
    if type(pk) is not int or not 1<=pk<=2**63-1:raise ValueError('Invalid campaign')
    row=Campaign.objects.select_for_update().filter(pk=pk,promoter=user).first()
    if not row:raise ValueError('Campaign not available')
    if action=='accept_campaign':
        if row.state=='active' and row.accepted_at and row.expires_at>now and eligible(row,now):return
        if row.state!='pending' or row.expires_at<=now or not eligible(row,now):raise ValueError('Campaign not available')
        row.state='active';row.accepted_at=now;row.save(update_fields=['state','accepted_at'])
    elif action=='leave_campaign':
        if row.state!='revoked':row.state='revoked';row.revoked_at=now;row.save(update_fields=['state','revoked_at'])
    else:raise ValueError('Unknown action')


@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def manage(request):
    from .owner_views056 import owner
    if not owner(request):return HttpResponseForbidden()
    notice=''
    if request.method=='POST':
        if not request.is_secure() or not settings.CW_OWNER_MFA_REQUIRED or not verified(request,OwnerMFA.objects.filter(user=request.user).first()) or time.time()-request.session['cw_owner_mfa']['at']>300:return HttpResponseForbidden('Fresh owner MFA required.')
        try:
            with transaction.atomic():
                now=timezone.now();action=request.POST.get('action')
                if action=='create':
                    uid=request.POST.get('promoter','');title=request.POST.get('title','').strip();role=request.POST.get('role');days=int(request.POST.get('days','0'))
                    if not 1<=len(title)<=120 or role not in {'ambassador','representative'} or not 1<=days<=90:raise ValueError('Invalid campaign')
                    user=StudentUser.objects.select_for_update().get(pk=uid,is_active=True,email_verified=True,is_staff=False)
                    member=AcademicMembership.objects.select_for_update().get(user=user,verified=True)
                    row=Campaign(code=secrets.token_hex(16),promoter=user,unit=member.unit,level=member.level,role=role,title=title,expires_at=now+timedelta(days=days),created_by=request.user)
                    if not allowed(user,'account',now) or not eligible(row,now):raise ValueError('Ineligible promoter')
                    if Campaign.objects.filter(promoter=user,state__in=['pending','active'],expires_at__gt=now).count()>=5:raise ValueError('Too many active campaigns')
                    row.save();notice='Campaign created. Promoter must accept in the app; no extra commission or privileges.'
                elif action=='review_outreach':
                    from .community_outreach_m48c import review
                    from cwic.owner_mfa055d import locked_owner_write
                    if not locked_owner_write(request):raise PermissionError('Owner authorization changed')
                    if set(request.POST)!={'csrfmiddlewaretoken','action','event_id','transition','expected_revision','reason','campaign_id'} or any(len(request.POST.getlist(k))!=1 for k in request.POST):raise ValueError('Invalid event review fields')
                    raw=request.POST['campaign_id'].strip()
                    review(request.user,int(request.POST['event_id']),request.POST['transition'],int(request.POST['expected_revision']),request.POST['reason'],int(raw) if raw else None);notice='Outreach review saved. No financial or campaign activation performed.'
                elif action=='review_referral_risk':
                    from cwic.owner_mfa055d import locked_owner_write
                    from cwic.models import University
                    from .community_incentive_m48c import review_risk
                    if not locked_owner_write(request):raise PermissionError('Owner authorization changed')
                    if set(request.POST)!={'csrfmiddlewaretoken','action','institution','commission_id','witness','expected_revision','decision','reason'} or any(len(request.POST.getlist(k))!=1 for k in request.POST):raise ValueError('Invalid risk review fields')
                    code=request.POST['institution']
                    if not 1<=len(code)<=80:raise ValueError('Invalid institution')
                    university=University.objects.get(code=code)
                    review_risk(request.user,university,now,int(request.POST['commission_id']),request.POST['witness'],int(request.POST['expected_revision']),request.POST['decision'],request.POST['reason'])
                    from urllib.parse import urlencode
                    return redirect(reverse('cw_owner_growth_campaigns_m03')+'?'+urlencode({'institution_growth':code,'incentive_review':'1'}))
                elif action=='review_attribution_risk':
                    from cwic.owner_mfa055d import locked_owner_write
                    from cwic.models import University
                    from .community_incentive_m48c import review_attribution_risk
                    if not locked_owner_write(request):raise PermissionError('Owner authorization changed')
                    if set(request.POST)!={'csrfmiddlewaretoken','action','institution','kind','attribution_id','witness','expected_revision','decision','reason'} or any(len(request.POST.getlist(k))!=1 for k in request.POST):raise ValueError('Invalid attribution review fields')
                    code=request.POST['institution']
                    if not 1<=len(code)<=80:raise ValueError('Invalid institution')
                    university=University.objects.get(code=code)
                    review_attribution_risk(request.user,university,now,request.POST['kind'],int(request.POST['attribution_id']),request.POST['witness'],int(request.POST['expected_revision']),request.POST['decision'],request.POST['reason'])
                    from urllib.parse import urlencode
                    return redirect(reverse('cw_owner_growth_campaigns_m03')+'?'+urlencode({'institution_growth':code,'incentive_review':'1'}))
                elif action=='review_challenge':
                    from .challenge_review_m08 import review
                    from .models import GrowthEnrollmentM03
                    goal_id=int(request.POST['goal'])
                    if not 1<=goal_id<=2**63-1 or not GrowthEnrollmentM03.objects.filter(pk=goal_id).exists():raise ValueError('Unknown goal')
                    review(request.user,goal_id,request.POST['evidence']);notice='Independent challenge evidence recorded. No reward authorized.'
                elif action=='revoke':
                    pk=int(request.POST['id'])
                    if not 1<=pk<=2**63-1:raise ValueError('Invalid campaign')
                    row=Campaign.objects.select_for_update().get(pk=pk);row.state='revoked';row.revoked_at=now;row.save(update_fields=['state','revoked_at']);notice='Campaign revoked.'
                else:raise ValueError('Unknown action')
        except (ValueError,KeyError,TypeError,ValidationError,ObjectDoesNotExist,PermissionError):notice='Request rejected. Check the verified account, representative grant and campaign settings.'
    rows=Campaign.objects.select_related('unit','promoter').annotate(registered=Count('growthcampaignattributionm03'),verified_accounts=Count('growthcampaignattributionm03',filter=Q(growthcampaignattributionm03__user__email_verified=True,growthcampaignattributionm03__user__is_active=True))).order_by('-pk')[:100]
    now=timezone.now()
    # Links only on the owner website, not in the Play-distributed app.
    data=[{'row':r,'link':reverse('cw_join')+'?campaign='+r.code if r.state=='active' and r.accepted_at and r.expires_at>now and eligible(r,now) else ''} for r in rows]
    from .community_outreach_m48c import owner_payload
    institution_growth=None
    incentives=None;referral_risk=None
    if request.method=='GET' and 'institution_growth' in request.GET:
        from .community_growth_m48c import institution_report
        review_renewals=request.GET.get('renewal_review')=='1'
        review_incentives=request.GET.get('incentive_review')=='1'
        if (review_renewals or review_incentives) and (not request.is_secure() or not settings.CW_OWNER_MFA_REQUIRED or not verified(request,OwnerMFA.objects.filter(user=request.user).first()) or time.time()-request.session['cw_owner_mfa']['at']>300):return HttpResponseForbidden('Fresh owner MFA required.')
        try:
            institution_growth=institution_report(request.user,request.GET['institution_growth'],now,request.GET.get('department_growth',''),review_renewals)
            if review_incentives:
                from cwic.models import University
                from .community_incentive_m48c import incentive_report,risk_report
                university=University.objects.get(code=request.GET['institution_growth'])
                incentives=incentive_report(request.user,now)
                referral_risk=risk_report(request.user,university,now)
                from .community_incentive_m48c import attribution_risk_report
                referral_risk['attribution_review']=attribution_risk_report(request.user,university,now)
        except (ValueError,PermissionError,ObjectDoesNotExist,ValidationError,DatabaseError):notice='Unknown institution or report unavailable.'
    response=render(request,'accounts/growth_campaigns_m03.html',{'notice':notice,'campaigns':data,'outreach_events':owner_payload(),'institution_growth':institution_growth,'incentives':incentives,'referral_risk':referral_risk,'selected_institution':request.GET.get('institution_growth','')});response['Cache-Control']='private, no-store';return response
