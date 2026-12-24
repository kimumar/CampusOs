import calendar,shutil
from datetime import datetime,timezone as tz,timedelta
from django.conf import settings
from django.db.models import Count,Sum
from django.utils import timezone
from accounts.models import SupportTicket,StudentUser
from .models import JournalLine,BankStatementLine,PayoutBankMatch
from .finance_rules053 import EXPENSE_ACCOUNTS
from .system_rules055c import budget_summary
from accounts.worker_rules_m07 import INFRASTRUCTURE_CAP_KOBO, INFRASTRUCTURE_ACCOUNTS

def owner_metrics(now=None):
    now=(now or timezone.now()).astimezone(tz.utc);start=datetime(now.year,now.month,1,tzinfo=tz.utc)
    expenses=JournalLine.objects.filter(account__in=EXPENSE_ACCOUNTS,entry__occurred_at__gte=start,entry__occurred_at__lte=now)
    def net(rows):
        amounts=rows.aggregate(d=Sum('debit_kobo'),c=Sum('credit_kobo'))
        return (amounts['d'] or 0)-(amounts['c'] or 0)
    spent=net(expenses.filter(account__in=INFRASTRUCTURE_ACCOUNTS))
    budget=budget_summary(spent,INFRASTRUCTURE_CAP_KOBO,now.day,calendar.monthrange(now.year,now.month)[1]) if spent>=0 else {'cap_kobo':INFRASTRUCTURE_CAP_KOBO,'basis':'Negative infrastructure expense total requires accounting review'}
    budget['total_operating_expense_kobo']=net(expenses)
    if spent>=0:budget['basis']='Recorded hosting, API and software expense only; excludes unrecorded commitments and non-infrastructure expenses.'
    support=list(SupportTicket.objects.filter(is_resolved=False).values('category').annotate(n=Count('pk')).order_by('-n','category')[:32])
    disk=shutil.disk_usage(settings.BASE_DIR)
    return {'budget':budget,'support':support,'old_open_support':SupportTicket.objects.filter(is_resolved=False,created_at__lt=now-timedelta(days=7)).count(),'verified_accounts':StudentUser.objects.filter(is_active=True,email_verified=True).count(),'new_verified_accounts_30d':StudentUser.objects.filter(is_active=True,email_verified=True,date_joined__gte=now-timedelta(days=30)).count(),'disk_free_bytes':disk.free,'disk_total_bytes':disk.total,'matched_payout_debits':PayoutBankMatch.objects.count(),'unclassified_bank_debits':BankStatementLine.objects.filter(signed_kobo__lt=0,payoutbankmatch__isnull=True).count()}
