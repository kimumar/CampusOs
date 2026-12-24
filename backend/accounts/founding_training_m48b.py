"""Use the same internal curriculum and progress store for founding-only students.
No community membership, appointment activation, credential or cash is granted.
"""
import hashlib
from django.utils import timezone
from .models import AmbassadorAppointmentM12 as Appointment
from .business_m09 import institution_eligible
from .appointment_credential_m48b import active
from .community_training_rules_m48b import founding_training_eligible


def current_appointment(user, binding, *, lock=False, now=None):
    now=timezone.now() if now is None else now
    if binding is None:return None
    qs=Appointment.objects.select_for_update() if lock else Appointment.objects
    row=qs.filter(user=user,university_id=binding.unit.university_id,state__in=('accepted','active')).first()
    if not row:return None
    agreement=bool(row.agreement_text and hashlib.sha256(row.agreement_text.encode()).hexdigest()==row.agreement_digest)
    if not founding_training_eligible(state=row.state,eligible=institution_eligible(row),agreement_valid=agreement,accepted_at=row.accepted_at,now=now,active_service=active(row,now) if row.state=='active' else False):return None
    return row
