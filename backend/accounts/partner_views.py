"""Small private partner portal, separate from student academic accounts."""
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect

from .models import (ReferralPartner, PartnerReferralCode, ReferralAttribution,
                     ReferralReward, SubscriptionPayment)


@require_GET
def referral_redirect(request, code):
    normalized = code.strip().upper()
    partner = ReferralPartner.objects.filter(code=normalized, active=True).first()
    if not partner:
        alias = PartnerReferralCode.objects.select_related('partner').filter(
            code=normalized, active=True, partner__active=True).first()
        partner = alias.partner if alias else None
    if not partner:
        raise Http404('Referral link is no longer available.')
    # Only a server-owned redirect destination, never a user-supplied URL.
    destination = settings.FRONTEND_URL.rstrip('/') + '/?' + urlencode({'ref': normalized})
    return redirect(destination)


@never_cache
@csrf_protect
@require_http_methods(['GET', 'POST'])
def partner_login(request):
    if request.method == 'POST':
        from .auth_input_r106 import email_value,password_value
        from .auth_throttles import browser_admit, LoginIPThrottle,password_verified
        email = email_value(request.POST.get('email'))
        password = request.POST.get('password')
        if not email or not password_value(password):
            return render(request,'accounts/partner_login.html',{'error':'Incorrect credentials.'},status=403)
        adapter,wait=browser_admit(request,LoginIPThrottle,email=email,password=True)
        if wait:
            response=render(request,'accounts/partner_login.html',{'error':'Too many attempts. Please retry later.'},status=429)
            response['Retry-After']=str(wait)
            return response
        user = authenticate(request, email=email, password=password)
        if user:password_verified(adapter)
        if user and user.is_active and (user.is_superuser or ReferralPartner.objects.filter(
                owner_user=user, active=True).exists()):
            login(request, user)
            return redirect('partner_dashboard')
        return render(request, 'accounts/partner_login.html',
                      {'error': 'Incorrect credentials or inactive partner account.'}, status=403)
    return render(request, 'accounts/partner_login.html')


@login_required(login_url='/partners/login/')
@require_GET
def partner_dashboard(request):
    if request.user.is_superuser:
        partners = ReferralPartner.objects.order_by('university', 'name')
        selected = request.GET.get('partner')
        partner = partners.filter(pk=selected).first() if selected else partners.first()
    else:
        partners = ReferralPartner.objects.filter(owner_user=request.user, active=True)
        partner = partners.first()
    if not partner:
        raise Http404('No partner account available.')
    referral_count = ReferralAttribution.objects.filter(partner=partner).count()
    verified_paid = ReferralReward.objects.filter(partner=partner).count()
    earned = ReferralReward.objects.filter(partner=partner).aggregate(total=Sum('amount_ngn'))['total'] or 0
    paid = ReferralReward.objects.filter(partner=partner, paid_out=True).aggregate(total=Sum('amount_ngn'))['total'] or 0
    base_link = request.build_absolute_uri('/r/')
    codes = [partner.code] + list(partner.extra_codes.filter(active=True).values_list('code', flat=True))
    period_totals = [ReferralReward.objects.filter(partner=partner, period_index=i).aggregate(
        v=Sum("amount_ngn"))["v"] or 0 for i in (1, 2, 3)]
    unpaid_entries = ReferralReward.objects.filter(partner=partner, paid_out=False).select_related('payment')
    overdue_count = sum(1 for item in unpaid_entries if item.payout_overdue)
    from django.conf import settings
    finance={'earned':earned,'paid':paid,'pending':earned-paid,'receivable':0}
    if getattr(settings,'CWIC_CANDIDATE_ENABLED',False):
        from cwic.finance055k import reward_summary
        entries=ReferralReward.objects.filter(partner=partner)
        finance=reward_summary(entries)
        period_totals=[reward_summary(entries.filter(period_index=i))['earned'] for i in (1,2,3)]
    return render(request, 'accounts/partner_dashboard.html', {
        'partner': partner, 'partners': partners if request.user.is_superuser else None,
        'referral_count': referral_count, 'verified_paid': verified_paid,
        'period_one': period_totals[0], 'period_two': period_totals[1], 'period_three': period_totals[2],
        **finance,
        'overdue_count': overdue_count,
        'links': [(code, base_link + code + '/') for code in codes],
    })


@login_required(login_url='/partners/login/')
@require_http_methods(['POST'])
def partner_logout(request):
    logout(request)
    return redirect('partner_login')
