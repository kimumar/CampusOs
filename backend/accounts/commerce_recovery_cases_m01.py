"""Durable, owner-reviewable provider case index. No charge/refund API calls."""
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from .models import CommerceRecoveryCaseM01
from .commerce_closure_rules_m01 import case_identity
from cwic.services import record_event


@transaction.atomic
def observe(provider,kind,identity,*,reference=''):
    key,digest=case_identity(provider,kind,identity,reference)
    row,created=CommerceRecoveryCaseM01.objects.get_or_create(key=key,defaults={'provider':provider,'kind':kind,'identity_digest':digest,'reference':reference})
    if not created:
        CommerceRecoveryCaseM01.objects.filter(pk=row.pk).update(occurrences=F('occurrences')+1,updated_at=timezone.now())
    else:
        record_event(key='commerce-case:'+key,kind='finance.commerce_recovery_opened',payload={'case_id':row.pk,'provider':provider,'kind':kind,'identity_digest':digest})
    return row


@transaction.atomic
def review_case(actor,pk,evidence,*,note):
    """Record an evidence review, not proof that money moved or a reservation cleared."""
    from .withdrawals_m01 import require_owner
    from cwic.finance055k import source_evidence
    require_owner(actor);source_evidence(evidence)
    if not isinstance(note,str) or not 10<=len(note.strip())<=240:raise ValueError('Review note required')
    row=CommerceRecoveryCaseM01.objects.select_for_update().get(pk=pk)
    record_event(key=f'commerce-case-review:{row.pk}:{evidence}',kind='finance.commerce_recovery_reviewed',payload={'case_id':row.pk,'evidence':evidence,'actor':str(actor.pk),'note':note.strip()})
    row.state='reviewed';row.save(update_fields=['state','updated_at']);return row
