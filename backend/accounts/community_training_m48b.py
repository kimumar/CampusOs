"""Authenticated training inside the existing community membership. No credential issuance."""
from django.db import transaction
from django.utils import timezone
from . import community_ambassador_m48a as community
from .models import CommunityTrainingProgressM48B as Progress
from .community_training_rules_m48b import MODULES,digest,grade,public_module,context_key,partnership_guide


def training_payload(membership=None, *, appointment=None):
    if (membership is None)==(appointment is None):raise ValueError('Exactly one training context required')
    kind='community' if membership is not None else 'founding'
    context=context_key(kind,(membership or appointment).pk)
    rows={(r.module,r.content_sha256):r for r in Progress.objects.filter(membership=membership,appointment=appointment,module__in=MODULES,content_sha256__in=[digest(m) for m in MODULES])}
    result=[]
    for module in MODULES:
        data=public_module(module);data.update(training_context=context,training_kind=kind,required=False);row=rows.get((module,data['sha256']))
        if module=='partnerships':data['optional_reference']=partnership_guide()
        data.update(completed=bool(row and row.completed_at),completed_at=row.completed_at.isoformat() if row and row.completed_at else None,attempts=row.attempts if row else 0,last_score=row.last_score if row else None)
        result.append(data)
    return result

@transaction.atomic
def submit(user,module,content_sha256,answers,acknowledged,training_context=None):
    score,total=grade(module,content_sha256,answers,acknowledged)
    user=community._current_student(user,lock=True,joining=True)
    binding=community._binding(user,lock=True)
    if binding is None:raise PermissionError('Current institution required')
    cohort=community.Cohort.objects.select_for_update().filter(university_id=binding.unit.university_id).first()
    row=community._current(user,lock=True)
    # Legacy clients can only submit against the original community membership.
    # Explicit new context prevents a stale form from recording training against
    # a replacement membership or another appointment.
    appointment=None
    if isinstance(training_context,str) and training_context.startswith('founding:'):
        from .founding_training_m48b import current_appointment
        appointment=current_appointment(user,binding,lock=True)
        if appointment is None or training_context!=context_key('founding',appointment.pk):raise PermissionError('Current accepted or active appointment required')
        row=None
    else:
        if not row or row.state!='active' or not community._eligible(user,binding,cohort,row):raise PermissionError('Current eligible membership required')
        if training_context is not None and training_context!=context_key('community',row.pk):raise PermissionError('Training context changed; reopen')
    progress,_=Progress.objects.select_for_update().get_or_create(membership=row,appointment=appointment,module=module,content_sha256=digest(module))
    if progress.completed_at:return progress
    if progress.attempts>=10000:raise ValueError('Attempt limit reached; contact support')
    progress.attempts+=1;progress.last_score=score
    if score==total:progress.completed_at=timezone.now()
    progress.save(update_fields=['attempts','last_score','completed_at'])
    if progress.completed_at:community.audit('community_training_completed',{'membership':row.pk if row else None,'appointment':appointment.pk if appointment else None,'module':module,'content_sha256':content_sha256,'attempts':progress.attempts})
    return progress
