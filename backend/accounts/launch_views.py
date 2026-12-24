"""Public landing, optional trial welcome, and owner-only launch readiness checks."""
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.db import DatabaseError
from .browser_entitlement_r200 import current_student, snapshot, unchanged
from .models import CampusBusinessSettings, ReferralPartner, PartnerReferralCode

def stores():
    # Store URLs MUST be official HTTPS URLs; launch flag independently controls display.
    result={}
    for platform, key in [('android','CAMPUS_WALK_GOOGLE_PLAY_URL'),('ios','CAMPUS_WALK_APP_STORE_URL')]:
        url=getattr(settings,key,'') or ''
        if url and not (url.startswith('https://play.google.com/store/') if platform=='android' else url.startswith('https://apps.apple.com/')):
            url=''
        result[platform]=url
    return result

def landing(request):
    ref=request.GET.get('ref','').strip().upper()[:24]
    from .models import StudentReferralCode
    known=bool(ref and (StudentReferralCode.objects.filter(code=ref,user__is_active=True,user__email_verified=True).exists() or ReferralPartner.objects.filter(code=ref,active=True).exists() or PartnerReferralCode.objects.filter(code=ref,active=True,partner__active=True).exists()))
    from .policy_runtime_m09 import prospective_display
    _,_,business=prospective_display(CampusBusinessSettings.current())
    return render(request,'accounts/cw_landing034.html',{'ref':ref if known else '', 'stores':stores(), 'business':business})

@login_required(login_url='/join/login/')
@never_cache
def welcome(request):
    from cwic.access056 import decisions
    if not request.user.email_verified:
        return render(request,'accounts/cw_welcome034.html',{'not_verified':True,'stores':stores()})
    try:
        user=current_student(request);before=snapshot(request,user)
        access=decisions(user,timezone.now())
        response=render(request,'accounts/cw_welcome034.html',{'stores':stores(), 'trial_end':user.trial_ends_at,
           'paid':access['paid_access'],'complimentary':access['state'] in ('lifetime','complimentary'),'sponsored':access['state']=='sponsored',
           'browser_access':before,'browser_mode':'online','browser_account_changed':True})
        if not unchanged(before,snapshot(request)):return HttpResponseForbidden('Account or access changed. Reopen.')
        return response
    except (PermissionError,DatabaseError):return HttpResponseForbidden('Current student access unavailable.')

@staff_member_required(login_url='/admin/login/')
def readiness(request):
    if not request.user.is_superuser:return HttpResponseForbidden('Owner only')
    from django.core import checks
    from django.core.mail import get_connection
    import os
    entries=[
       ('Public HTTPS website',bool(getattr(settings,'CAMPUS_WALK_PUBLIC_URL','').startswith('https://'))),
       ('Paystack secret configured',bool(getattr(settings,'PAYSTACK_SECRET_KEY',''))),
       ('Production debug off',not settings.DEBUG),
       ('Secure session cookie',bool(settings.SESSION_COOKIE_SECURE)),
       ('Secure CSRF cookie',bool(settings.CSRF_COOKIE_SECURE)),
       ('HTTPS redirect',bool(settings.SECURE_SSL_REDIRECT)),
       ('HSTS active',bool(settings.SECURE_HSTS_SECONDS)),
       ('Google Play official link',bool(stores()['android'])),
       ('App Store official link',bool(stores()['ios'])),
    ]
    return render(request,'accounts/cw_readiness034.html',{'checks':entries,'is_ready':all(v for _,v in entries)})
