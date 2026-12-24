"""Owner-activated withdrawal policy; old reservations retain their original minimum."""
from django.db import transaction
from .models import CampusBusinessSettings,WithdrawalMinimumActivationM14
from .business_m09 import current,owner,audit
from .business_rules_m09 import validate
from .withdrawal_rules_m01 import MINIMUM_KOBO,validated_minimum


def active_minimum():
    row=WithdrawalMinimumActivationM14.objects.select_related('policy').order_by('-pk').first()
    if row is None:return None,MINIMUM_KOBO
    if validate(row.policy.configuration)['minimum_payout_kobo']!=row.minimum_kobo:raise ValueError('Withdrawal policy evidence mismatch')
    return row,validated_minimum(row.minimum_kobo)


@transaction.atomic
def activate(actor,expected_policy,expected_activation,reason):
    owner(actor,lock=True)
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Reason required')
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    version,config=current();old,_=active_minimum()
    if version is None or version.pk!=expected_policy or (old.pk if old else 0)!=expected_activation:raise ValueError('Policy changed; reload and review')
    if old and old.policy_id==version.pk:return old
    row=WithdrawalMinimumActivationM14.objects.create(policy=version,minimum_kobo=validated_minimum(config['minimum_payout_kobo']),actor=actor,reason=reason.strip())
    audit('withdrawal_minimum_activated',{'activation':row.pk,'policy':version.pk,'minimum_kobo':row.minimum_kobo,'actor':str(actor.pk)})
    return row


def reservation_minimum(row):
    amount=validated_minimum(row.minimum_kobo_at_request)
    if row.minimum_activation_id is None:
        if amount!=MINIMUM_KOBO:raise ValueError('Legacy withdrawal minimum mismatch')
    elif row.minimum_activation.minimum_kobo!=amount or validate(row.minimum_activation.policy.configuration)['minimum_payout_kobo']!=amount:
        raise ValueError('Withdrawal minimum evidence mismatch')
    return amount
