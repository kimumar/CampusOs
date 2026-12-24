from django.utils import timezone
from django.db.models import Sum,Q
from accounts.models import ReferralReward
from .finance_math051 import kobo
from .models import JournalEntry,PaymentReversal055k

def preview(actor,partner_id,limit=100):
    if not actor.is_active or not actor.is_superuser:raise PermissionError('Owner required')
    if type(partner_id) is not int or partner_id<=0 or type(limit) is not int or not 1<=limit<=500:raise ValueError('Invalid payout selection')
    rows=list(ReferralReward.objects.filter(partner_id=partner_id,paid_out=False,payment__verified=True,payment__verified_at__isnull=False).order_by('created_at','pk')[:limit+1]);more=len(rows)>limit;rows=rows[:limit]
    reversals={r['payment_id']:r['n'] for r in PaymentReversal055k.objects.filter(payment_id__in=[r.payment_id for r in rows],commission_paid=False).values('payment_id').annotate(n=Sum('commission_kobo'))}
    refs=set(JournalEntry.objects.filter(reference__in=[f'reward:{r.pk}' for r in rows]).values_list('reference',flat=True))
    items=[];exceptions=[]
    for r in rows:
        net=kobo(r.amount_ngn)-reversals.get(r.payment_id,0)
        if net<=0 or f'reward:{r.pk}' not in refs:exceptions.append(r.pk);continue
        items.append({'reward_id':r.pk,'net_kobo':net,'earned_at':r.created_at.isoformat()})
    return {'partner_id':partner_id,'items':items,'total_kobo':sum(r['net_kobo'] for r in items),'review_required_reward_ids':exceptions,'truncated':more,'generated_at':timezone.now().isoformat(),'status':'preview_only_not_approved_or_sent'}
