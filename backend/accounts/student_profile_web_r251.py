"""Same-origin adapters for existing notification, referral and account services.
No notification worker, new reward rules, account store or payment mechanism.
"""
from types import SimpleNamespace
from uuid import uuid4
from django.contrib.auth import logout
from django.core import signing
from django.http import HttpResponseBadRequest,HttpResponseForbidden
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods,require_GET
from rest_framework.exceptions import Throttled
from .student_web_r133 import student_route,_render,_form_marker,_marker_valid
from .remote_enforcement_m11_r36 import fresh_content_state
from .student_hub_web_r249 import overview_promotion


def fields(request,expected):
    return (_marker_valid(request) and set(request.POST)==({'csrfmiddlewaretoken','account_marker'}|set(expected))
            and all(len(request.POST.getlist(k))==1 for k in request.POST))


def account_allowed(request):
    return fresh_content_state(request.user,'account',rights=True) is not None


def inbox_links(row):
    # Never render an arbitrary supplied destination. Existing destination rechecks audience.
    kind,path=row.get('kind'),row.get('path')
    if kind=='connect' and path=='connect/':return reverse('cw_student_campus_section_r142',args=['notices'])
    if kind=='opportunity' and path=='opportunities/applications/':return reverse('cw_student_opportunities_r137')+'?mode=saved'
    if kind=='ambassador_report' and path=='ambassador-report/':return reverse('cw_student_ambassador_m12')
    if kind=='circle' and isinstance(path,str):
        import re
        m=re.fullmatch(r'circles/([1-9][0-9]{0,17})/sessions/',path)
        if m:return reverse('cw_student_circle_r241',kwargs={'pk':int(m[1])})
    return ''


@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def inbox(request):
    from cwic.notification053 import inbox_data
    from cwic.completion055 import notification_preferences_data
    from cwic.notification_rules055 import CATEGORIES
    if not account_allowed(request):return HttpResponseForbidden('Notifications unavailable.')
    if request.method=='POST':
        allowed={'csrfmiddlewaretoken','account_marker','action','categories','quiet_start','quiet_end','remote_enabled'}
        if not _marker_valid(request) or not {'csrfmiddlewaretoken','account_marker','action','quiet_start','quiet_end'}<=set(request.POST) or set(request.POST)-allowed or any(len(request.POST.getlist(k))!=1 for k in request.POST if k!='categories') or request.POST.get('action')!='preferences':return HttpResponseBadRequest('Invalid preference request.')
        def minute(raw):
            if raw=='':return None
            if not isinstance(raw,str) or len(raw)!=5 or raw[2]!=':' or not raw[:2].isascii() or not raw[:2].isdecimal() or not raw[3:].isascii() or not raw[3:].isdecimal():raise ValueError()
            h,m=int(raw[:2]),int(raw[3:]);
            if h>23 or m>59:raise ValueError()
            return h*60+m
        try:
            if request.POST.get('remote_enabled','') not in ('','yes'):raise ValueError()
            prefs={'categories':request.POST.getlist('categories'),'quiet_start_utc':minute(request.POST.get('quiet_start','')),'quiet_end_utc':minute(request.POST.get('quiet_end','')),'remote_enabled':request.POST.get('remote_enabled')=='yes'}
        except ValueError:return HttpResponseBadRequest('Invalid UTC quiet hours.')
        result=notification_preferences_data(SimpleNamespace(user=request.user,method='PUT',data=prefs))
        if result.status_code!=200:return HttpResponseBadRequest('Notification preferences unavailable or invalid.')
        return redirect('cw_student_inbox_r251')
    pref=notification_preferences_data(request)
    if pref.status_code!=200:return HttpResponseForbidden('Notifications unavailable.')
    def clock(value):return '' if value is None else f'{value//60:02d}:{value%60:02d}'
    result=inbox_data(request)
    if result.status_code!=200:return HttpResponseForbidden('Notifications unavailable.')
    now=timezone.now();rows=[];seen=set()
    for row in result.data['results'][:250]:
        key=row.get('key');expiry=row.get('expires_at');kind=row.get('kind')
        if not isinstance(key,str) or key in seen or not expiry or expiry<=now:continue
        if kind not in ('service_notice','connect','circle','opportunity','ambassador_report'):continue
        link=inbox_links(row)
        if kind!='service_notice' and not link:continue
        seen.add(key);rows.append({'title':row['title'],'kind':kind,'body':row.get('body','') if kind=='service_notice' else '', 'expires_at':expiry,'link':link})
    promo=overview_promotion(request.user,'notifications') if len(rows)>=2 else {'promotion':None,'placement_available':False}
    return _render(request,screen='inbox_r251',inbox_first=rows[:1],inbox_rest=rows[1:],pref=pref.data,notification_categories=sorted(CATEGORIES),quiet_start=clock(pref.data['quiet_start_utc']),quiet_end=clock(pref.data['quiet_end_utc']),**promo)


@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def referrals(request):
    from .dashboard_sync_m16 import account_snapshot,PolicySnapshotChanged
    from .student_referrals import ensure_code
    from .withdrawals_m01 import request_withdrawal
    if not account_allowed(request):return HttpResponseForbidden('Referral information unavailable.')
    if request.method=='POST':
        action=request.POST.get('action')
        if action=='invite' and fields(request,{'action'}):
            ensure_code(request.user);return redirect('cw_student_referrals_r251')
        if action!='withdraw' or not fields(request,{'action','token','bank_code','account_number','confirm'}):return HttpResponseBadRequest('Invalid referral request.')
        if not request.is_secure() or request.POST['confirm']!='yes':return HttpResponseForbidden('Secure explicit confirmation required.')
        try:
            proof=signing.loads(request.POST['token'],salt='cw.web.referral.withdraw.r251',max_age=300)
            if proof['account']!=str(request.user.pk) or proof['marker']!=_form_marker(request):raise PermissionError()
            request_withdrawal(request.user,proof['amount'],proof['key'],request.POST['bank_code'],request.POST['account_number'],policy_revision=proof['revision'])
        except (ValueError,TypeError,KeyError,PermissionError,signing.BadSignature):
            return HttpResponseBadRequest('Unable to confirm withdrawal. Review current terms and existing request status before trying again.')
        return redirect('cw_student_referrals_r251')
    try:info=account_snapshot(request.user)
    except (PermissionError,PolicySnapshotChanged):return HttpResponseForbidden('Financial information changed. Reopen.')
    ref,wd=info['referrals'],info['withdrawals'];code=ref.get('code');token=''
    # Canonical wallet may use decimal strings; never coerce arbitrary floats.
    def amount(v):
        if type(v) is int and v>=0:return v
        if isinstance(v,str) and v.isascii() and v.isdecimal() and len(v)<=18:return int(v)
        return None
    available,minimum=amount(wd.get('available_kobo')),amount(wd.get('minimum_payout_kobo'))
    if request.is_secure() and wd.get('enabled') is True and available is not None and minimum and available>=minimum and isinstance(info.get('policy_revision'),str):
        token=signing.dumps({'account':str(request.user.pk),'marker':_form_marker(request),'amount':available,'key':str(uuid4()),'revision':info['policy_revision']},salt='cw.web.referral.withdraw.r251')
    def money(v):
        n=amount(v);return 'Unavailable' if n is None else f'₦{n//100:,}.{n%100:02d}'
    return _render(request,screen='referrals_r251',referral=ref,withdrawals=wd,invite_url=request.build_absolute_uri(reverse('student_invite_redirect',kwargs={'code':code})) if code and request.is_secure() else '',withdrawal_token=token,available_money=money(available),minimum_money=money(minimum),pending_money=money(wd.get('pending_kobo')),paid_money=money(wd.get('paid_kobo')),reward_max=money(ref.get('personal_terms',{}).get('maximum_kobo')))


@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def security(request):
    if not account_allowed(request):return HttpResponseForbidden('Account unavailable.')
    if request.method=='POST':
        if not fields(request,{'current_password','new_password','confirm_password'}):return HttpResponseBadRequest('Invalid password request.')
        if request.POST['new_password']!=request.POST['confirm_password']:return _render(request,screen='security_r251',security_error='New passwords do not match.')
        from .views import change_password_data
        try:result=change_password_data(SimpleNamespace(user=request.user,data={'current_password':request.POST['current_password'],'new_password':request.POST['new_password']},META=request.META))
        except Throttled:return HttpResponseBadRequest('Too many attempts. Try again later.')
        if result.status_code!=200:return _render(request,screen='security_r251',security_error=result.data.get('detail','Password change unavailable.'))
        logout(request);return redirect('cw_student_sign_in_r133')
    return _render(request,screen='security_r251')
