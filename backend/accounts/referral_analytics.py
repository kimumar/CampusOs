from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import render
from django.db.models import Sum
from .models import ReferralPartner, ReferralAttribution, ReferralReward, ReferralLinkVisit


@login_required(login_url="/partners/login/")
def analytics(request):
    if request.user.is_superuser:
        partners = ReferralPartner.objects.order_by("university", "name")
        selected = request.GET.get("partner")
        try:
            partner = partners.filter(pk=int(selected)).first() if selected and len(selected)<=18 and selected.isdecimal() else partners.first() if not selected else None
        except (ValueError,OverflowError):
            partner = None
    else:
        partners = None
        partner = ReferralPartner.objects.filter(owner_user=request.user, active=True).first()
    if partner is None:
        if request.user.is_superuser and request.user.is_staff:
            from django.utils import timezone
            return render(request,'accounts/owner_domain056.html',{'board_key':'referral','refreshed056':timezone.now(),'empty056':'No partner is available for the selected record. Open Partner administration to review or add partners.'})
        raise Http404("No available partner")
    rewards = ReferralReward.objects.filter(partner=partner)
    from django.conf import settings
    if getattr(settings,'CWIC_CANDIDATE_ENABLED',False):
        from cwic.finance055k import reward_summary
        finance=reward_summary(rewards)
        finance['monthly_rewards']=reward_summary(rewards.filter(payment__plan='monthly'))['earned']
        finance['quarterly_rewards']=reward_summary(rewards.filter(payment__plan='quarterly'))['earned']
    else:
        finance={"monthly_rewards": rewards.filter(payment__plan="monthly").aggregate(v=Sum("amount_ngn"))["v"] or 0,
                 "quarterly_rewards": rewards.filter(payment__plan="quarterly").aggregate(v=Sum("amount_ngn"))["v"] or 0,
                 "earned": rewards.aggregate(v=Sum("amount_ngn"))["v"] or 0,
                 "paid": rewards.filter(paid_out=True).aggregate(v=Sum("amount_ngn"))["v"] or 0,
                 "pending": rewards.filter(paid_out=False).aggregate(v=Sum("amount_ngn"))["v"] or 0,
                 "receivable":0}
    return render(request, "accounts/referral_analytics.html", {
        "partner": partner, "partners": partners,
        "unique_visits": ReferralLinkVisit.objects.filter(partner=partner).count(),
        "registrations": ReferralAttribution.objects.filter(partner=partner).count(),
        "paid_subscribers": rewards.values("user_id").distinct().count(),
        **finance,
        "links": [partner.code] + list(partner.extra_codes.filter(active=True).values_list("code", flat=True)),
    })
