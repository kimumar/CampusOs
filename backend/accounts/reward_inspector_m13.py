"""Evidence-backed review of a prospective personal reward assignment, never cash."""
from django.db import transaction
from .models import ReferralPolicyBindingM13,ReferralAttribution,StudentReferralAttribution
from .business_m09 import owner
from .settled_evidence_m13 import complete_current_history
from .attribution_rules_m13 import planned_personal


@transaction.atomic
def inspect(actor,user_id):
    owner(actor)
    a=StudentReferralAttribution.objects.select_related('referrer').get(user_id=user_id)
    if ReferralAttribution.objects.filter(user_id=user_id).exists():raise ValueError('Partner attribution conflict')
    b=ReferralPolicyBindingM13.objects.filter(attribution=a).first()
    if b is None:raise ValueError('Historical referral has no prospective policy binding')
    rows=complete_current_history(user_id)
    if any(r['service_start']<b.bound_at for r in rows):raise ValueError('Payment predates binding')
    amounts=[planned_personal(b.configuration,b.kind,r['evidence_ordinal']) for r in rows]
    return {'binding':b.pk,'policy':b.policy_id,'kind':b.kind,'local_periods':len(rows),
            'planned_personal_kobo':sum(amounts),'provider_history_independently_complete':False,
            'payable':False,'warning':'Local recorded history only. No accrual, payout or replacement of ordinary commission.'}
