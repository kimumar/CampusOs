"""Reconstruct source-backed journal entries, not a claim of bank settlement.
All monetary amounts are integer kobo. Missing dates remain exceptions.
"""
from datetime import timezone as tz
from decimal import Decimal
from django.db.models import Sum
from django.utils import timezone
from accounts.models import SubscriptionPayment, ReferralReward
from .models import JournalEntry, JournalLine
from .services import post_journal
from .finance_math051 import kobo, earned_amount


def reconcile(*, now=None, limit=500):
    now=now or timezone.now()
    if not 1<=limit<=5000: raise ValueError('Invalid batch')
    result={'receipts':0,'commissions':0,'payouts':0,'recognitions':0,'exceptions':0}
    # Source records with no journal are retrieved in bounded batches. Do not guess dates.
    receipts=SubscriptionPayment.objects.filter(verified=True,verified_at__isnull=False,amount_ngn__gt=0).order_by('pk')
    # Avoid rescanning historical rows on every run by selecting missing references in SQL.
    from django.db.models import OuterRef, Exists, Value, CharField, F
    from django.db.models.functions import Concat, Cast
    def missing(q, prefix):
        return q.annotate(jref=Concat(Value(prefix),Cast('pk',CharField()))).filter(~Exists(JournalEntry.objects.filter(reference=OuterRef('jref'))))
    for p in missing(receipts,'receipt:')[:limit]:
        if not p.amount_ngn: result['exceptions']+=1; continue
        n=kobo(p.amount_ngn)
        post_journal(reference=f'receipt:{p.pk}',occurred_at=p.verified_at,description='Verified subscription; settlement not independently matched',lines=[('provider_clearing',n,0),('deferred_revenue',0,n)])
        result['receipts']+=1
    rewards=ReferralReward.objects.filter(payment__verified=True,payment__verified_at__isnull=False,amount_ngn__gt=0).select_related('payment').order_by('pk')
    for r in missing(rewards,'reward:')[:limit]:
        n=kobo(r.amount_ngn)
        if not n: continue
        post_journal(reference=f'reward:{r.pk}',occurred_at=r.created_at,description='Recorded referral commission',lines=[('commission_expense',n,0),('partner_payable',0,n)])
        result['commissions']+=1
    from .finance055k import reward_due, recognized_amount, verify_reversal_source
    for r in missing(rewards.filter(paid_out=True,paid_at__isnull=False),'payout:')[:limit]:
        if not JournalEntry.objects.filter(reference=f'reward:{r.pk}').exists(): continue
        n=reward_due(r)
        if not n: continue
        post_journal(reference=f'payout:{r.pk}',occurred_at=r.paid_at,description='Recorded payout; bank match outstanding',lines=[('partner_payable',n,0),('payout_clearing',0,n)])
        result['payouts']+=1
    # Recognize by UTC day. Each day is independently replayable, including missed runs.
    # Only fully completed UTC days; daily cumulative allocation ensures exact total.
    from datetime import timedelta, datetime, time
    from django.db import transaction
    from django.core.exceptions import ObjectDoesNotExist
    cutoff=datetime.combine(now.astimezone(tz.utc).date(),time.min,tzinfo=tz.utc)
    # Find incomplete recognition via a terminal marker on the final day. Missing
    # historical service intervals are deliberately excluded and counted below.
    eligible=receipts.filter(service_starts_at__lt=cutoff,service_ends_at__gt=F("service_starts_at")).annotate(jref=Concat(Value('recognized:'),Cast('pk',CharField()))).filter(~Exists(JournalEntry.objects.filter(reference=OuterRef('jref'))))
    eligible=eligible.annotate(dayref=Concat(Value('earned:'),Cast('pk',CharField()),Value(':'+cutoff.date().isoformat()))).filter(~Exists(JournalEntry.objects.filter(reference=OuterRef('dayref'))))
    from .models import PaymentReversal055k
    from django.db.models import Subquery, BigIntegerField
    from django.db.models.functions import Coalesce
    reversals=PaymentReversal055k.objects.filter(payment_id=OuterRef('pk')).order_by().values('payment_id').annotate(n=Sum('amount_kobo')).values('n')
    eligible=eligible.annotate(refunded_kobo=Coalesce(Subquery(reversals,output_field=BigIntegerField()),Value(0),output_field=BigIntegerField())).filter(refunded_kobo__lt=F('amount_ngn')*100)
    for p in eligible[:limit]:
        a,b=p.service_starts_at,p.service_ends_at
        if b<=a: result['exceptions']+=1;continue
        # Lock payment to serialize recognition and ensure receipt exists.
        with transaction.atomic():
            p=SubscriptionPayment.objects.select_for_update().get(pk=p.pk)
            if not JournalEntry.objects.filter(reference=f'receipt:{p.pk}').exists():continue
            end=min(b,cutoff)
            # One catch-up entry per cutoff, with a separate terminal reference.
            ref=f'recognized:{p.pk}' if end==b else f'earned:{p.pk}:{cutoff.date().isoformat()}'
            if JournalEntry.objects.filter(reference=ref).exists():continue
            # Revalidate the original receipt and every final reversal before
            # recognition. A corrupted source may not manufacture retained revenue.
            gross=kobo(p.amount_ngn)
            if sorted(JournalLine.objects.filter(entry__reference=f'receipt:{p.pk}').values_list('account','debit_kobo','credit_kobo')) != [('deferred_revenue',0,gross),('provider_clearing',gross,0)]:
                result['exceptions']+=1;continue
            history=list(PaymentReversal055k.objects.filter(payment=p).order_by('pk')[:501])
            if len(history)>500:
                result['exceptions']+=1;continue
            try:
                reversed_gross=sum(verify_reversal_source(r,p) for r in history)
            except (ValueError,KeyError,TypeError,ObjectDoesNotExist):
                result['exceptions']+=1;continue
            if reversed_gross>gross:
                result['exceptions']+=1;continue
            previous=recognized_amount(p)
            target=earned_amount(gross-reversed_gross,a,b,end)
            delta=target-previous
            if delta<0: result['exceptions']+=1;continue
            if delta:
                latest_reversal=JournalEntry.objects.filter(reference__in=[f'reversal:{i}' for i in PaymentReversal055k.objects.filter(payment=p).values_list('pk',flat=True)]).order_by('-occurred_at').values_list('occurred_at',flat=True).first()
                if latest_reversal and cutoff<latest_reversal:continue
                posted_at=max(end,latest_reversal) if latest_reversal else end
                # Do not backdate or silently move late recognition into another
                # month. Leave it for the existing owner period-adjustment path.
                from .models import FinanceClose
                close=FinanceClose.objects.select_for_update().filter(pk=1).first()
                if close and close.closed_before and posted_at<close.closed_before:
                    result['exceptions']+=1;continue
                post_journal(reference=ref,occurred_at=posted_at,description='Earned subscription revenue',lines=[('deferred_revenue',delta,0),('subscription_revenue',0,delta)])
                result['recognitions']+=1
            # Zero amounts must never generate fake balancing journal lines.
    result['missing_service_intervals']=receipts.filter(service_starts_at__isnull=True).count()+receipts.filter(service_starts_at__isnull=False,service_ends_at__isnull=True).count()
    result['missing_verified_dates']=SubscriptionPayment.objects.filter(verified=True,verified_at__isnull=True).count()
    result['missing_payout_dates']=ReferralReward.objects.filter(paid_out=True,paid_at__isnull=True).count()
    return result
