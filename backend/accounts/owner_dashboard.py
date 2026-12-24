"""Private, low-query business overview. Django Admin remains the editing system."""
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Sum, Count, Q
from django.utils import timezone
from django.http import HttpResponseForbidden
from django.shortcuts import render
from .models import (StudentUser, CampusBusinessSettings, ReferralPartner,
                     SubscriptionPayment, ReferralReward, SupportTicket)

@staff_member_required(login_url='/admin/login/')
def dashboard(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden('Only the Campus Walk owner can see this dashboard.')
    from .policy_runtime_m09 import prospective_display
    _,_,config=prospective_display(CampusBusinessSettings.current())
    students = StudentUser.objects.filter(is_staff=False)
    payments = SubscriptionPayment.objects.filter(verified=True)
    ledger = ReferralReward.objects.select_related("partner", "payment", "user")
    partner_summaries = []
    finance_enabled=getattr(settings,"CWIC_CANDIDATE_ENABLED",False)
    if finance_enabled:
        from cwic.finance055k import reward_summary
        totals=reward_summary(ledger)
    for partner in ReferralPartner.objects.order_by("university", "name"):
        entries = ledger.filter(partner=partner)
        by_period = {i: entries.filter(period_index=i).aggregate(v=Sum("amount_ngn"))["v"] or 0 for i in (1, 2, 3)}
        owed = entries.filter(paid_out=False).aggregate(v=Sum("amount_ngn"))["v"] or 0
        paid = entries.filter(paid_out=True).aggregate(v=Sum("amount_ngn"))["v"] or 0
        net=reward_summary(entries) if finance_enabled else {"earned":paid+owed,"paid":paid,"pending":owed,"receivable":0}
        if finance_enabled:by_period={i:reward_summary(entries.filter(period_index=i))["earned"] for i in (1,2,3)}
        partner_summaries.append({"partner": partner, "one": by_period[1], "two": by_period[2],
                                  "three": by_period[3], "paid": net["paid"], "owed": net["pending"],
                                  "earned": net["earned"],"receivable":net["receivable"]})
    return render(request, 'accounts/owner_dashboard.html', {
        'settings': config,
        'cwic_enabled': getattr(settings,'CWIC_CANDIDATE_ENABLED',False),
        'student_count': students.count(),
        'active_paid_count': students.filter(Q(paid_until__gt=timezone.now())|Q(google_paid_until__gt=timezone.now())).count(),
        'verified_revenue': payments.aggregate(v=Sum('amount_ngn'))['v'] or 0,
        'partner_count': ReferralPartner.objects.count(),
        'rewards_owed': totals['pending'] if finance_enabled else (ReferralReward.objects.filter(paid_out=False).aggregate(v=Sum('amount_ngn'))['v'] or 0),
        'commission_recovery':totals['receivable'] if finance_enabled else 0,
        'partner_summaries': partner_summaries,
        'reward_entries': ledger.order_by("-created_at")[:100],
        'rewards_paid': totals['paid'] if finance_enabled else (ledger.filter(paid_out=True).aggregate(v=Sum("amount_ngn"))["v"] or 0),
        'overdue_rewards_count': sum(1 for entry in ledger.filter(paid_out=False).select_related('payment').iterator() if entry.payout_overdue),
        'support_open': SupportTicket.objects.filter(is_resolved=False).count(),
    })
