"""Independent owner-reviewed evidence; no cash, entitlement, or certificate grants."""
from django.db import transaction
from django.utils import timezone
from cwic.models import DomainEvent,FinanceAttachment
from cwic.finance055k import source_evidence
from cwic.services import record_event
from .withdrawals_m01 import require_owner
from .models import GrowthEnrollmentM03,StudentUser

@transaction.atomic
def review(actor,goal_id,digest):
    require_owner(actor)
    from .growth_server_m03 import progress,day
    goal=GrowthEnrollmentM03.objects.select_for_update().get(pk=goal_id)
    user=StudentUser.objects.select_for_update().get(pk=goal.user_id,is_active=True,email_verified=True,is_staff=False)
    if actor.pk==user.pk or day(timezone.now())<=goal.end_day or not progress(user,goal,day(timezone.now()))['achieved']:raise ValueError('Ended qualifying goal and independent review required')
    source_evidence(digest)
    proof=FinanceAttachment.objects.select_for_update().get(sha256=digest)
    if proof.uploaded_by_id==user.pk or DomainEvent.objects.filter(kind='academic.challenge_reviewed_m08',payload__evidence=digest).exists():raise ValueError('Independent unique supporting evidence required')
    return record_event(key=f'challenge-review:{goal.pk}',kind='academic.challenge_reviewed_m08',payload={'goal':goal.pk,'reviewer':str(actor.pk),'evidence':digest,'reward_authorized':False})
