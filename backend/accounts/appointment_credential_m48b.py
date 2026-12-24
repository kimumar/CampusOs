"""Appointment letters in the existing M48B credential registry, not a new grant path."""
import hashlib
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from . import community_ambassador_m48a as community
from .business_m09 import institution_eligible
from cwic.access056 import allowed
from .models import AmbassadorAppointmentM12 as Appointment,AmbassadorServicePeriodM12 as Period,CommunityTrainingCredentialM48B as Credential,StudentUser
from .appointment_credential_rules_m48b import VERSION,PUBLIC_CONSENT,CONSENT_DIGEST,appointment_snapshot,snapshot_digest,current_service,service_intervals


def snapshot(row):
    if hashlib.sha256(row.agreement_text.encode()).hexdigest()!=row.agreement_digest:raise ValueError('Appointment agreement requires review')
    return appointment_snapshot(appointment_id=row.pk,university_id=row.university_id,role=row.role,accepted_at=row.accepted_at,activated_at=row.activated_at,policy_id=row.policy_id,agreement_digest=row.agreement_digest)


def active(row,now=None):
    now=timezone.now() if now is None else now
    try:snapshot(row)
    except ValueError:return False
    periods=list(Period.objects.filter(appointment=row,closed_at__isnull=True).values_list('starts_at','expires_at')[:2])
    return current_service(state=row.state,eligible=bool(institution_eligible(row) and allowed(row.user,'account',now)),activated_at=row.activated_at,service_until=row.service_until,periods=periods,now=now)


def status(row):
    if row.revoked_at:return 'revoked'
    try:
        if row.curriculum_version!=VERSION or row.appointment_snapshot!=snapshot(row.appointment) or snapshot_digest(row.appointment_snapshot)!=row.curriculum_sha256:return 'review_required'
    except ValueError:return 'review_required'
    return 'valid' if active(row.appointment) else 'inactive'


@transaction.atomic
def issue(actor,appointment_id,expected_digest,reason):
    from .community_credential_m48b import _reason
    community.owner(actor,lock=True);reason=_reason(reason)
    if type(appointment_id) is not int or appointment_id<1:raise ValueError('Reviewed appointment required')
    uid=Appointment.objects.values_list('user_id',flat=True).get(pk=appointment_id)
    user=StudentUser.objects.select_for_update().get(pk=uid)
    row=Appointment.objects.select_for_update().get(pk=appointment_id,user=user)
    # All lifecycle mutations already serialize on this user and appointment.
    evidence=snapshot(row);digest=snapshot_digest(evidence)
    if expected_digest!=digest or not active(row):raise ValueError('Current active reviewed appointment required')
    previous=Credential.objects.select_for_update().filter(appointment=row,curriculum_version=VERSION).order_by('-pk').first()
    if previous and not previous.revoked_at:
        if previous.curriculum_sha256==digest and previous.appointment_snapshot==evidence:return previous
        raise ValueError('Revoke the outdated record before reissue')
    record=Credential.objects.create(appointment=row,curriculum_version=VERSION,curriculum_sha256=digest,institution_label=row.university.name,appointment_snapshot=evidence,issued_by=actor,issue_reason=reason,supersedes=previous)
    community.audit('appointment_credential_issued',{'credential':str(record.reference),'appointment':row.pk,'actor':str(actor.pk),'reason':reason,'snapshot_sha256':digest});return record


def private_payload(user):
    records=[]
    for row in Credential.objects.filter(appointment__user=user,curriculum_version=VERSION).select_related('appointment__user','appointment__university').order_by('-pk')[:50]:
        records.append({'id':row.pk,'reference':str(row.reference),'institution':row.institution_label,'version':row.curriculum_version,'issued_at':row.issued_at.isoformat(),'role':row.appointment_snapshot.get('role') if isinstance(row.appointment_snapshot,dict) else None,'activated_at':row.appointment_snapshot.get('activated_at') if isinstance(row.appointment_snapshot,dict) else None,'status':status(row),'revision':row.revision,'verify_path':reverse('cw_community_training_verify_m48b',kwargs={'token':row.public_token}) if row.public_token else None})
    appointments=list(Appointment.objects.filter(user=user).select_related('university').order_by('-pk')[:51]);portfolio=[];now=timezone.now()
    for app in appointments[:50]:
        # Include only accepted, activated and policy-bound historical appointments.
        try:snapshot(app)
        except ValueError:continue
        intervals=list(Period.objects.filter(appointment=app).order_by('starts_at').values_list('starts_at','expires_at','closed_at')[:101])
        try:
            if not intervals or (app.state!='active' and any(closed is None for _,_,closed in intervals)):raise ValueError('Incomplete recorded history')
            observed,seconds=service_intervals(intervals,now)
        except ValueError:observed,seconds=None,None
        portfolio.append({'institution':app.university.name,'role':app.role,'state':app.state,'activated_at':app.activated_at.isoformat(),'recorded_service_intervals':observed,'recorded_service_seconds':seconds})
    return {'consent':PUBLIC_CONSENT,'consent_sha256':CONSENT_DIGEST,'records':records,'portfolio':portfolio,'portfolio_truncated':len(appointments)>50}


def export_text(data):
    lines=['Campus Walk — Private appointment and service portfolio','Generated from recorded appointment and service evidence. Not employment, accreditation or financial entitlement.','Service totals are observed recorded intervals only, not a claim of hours worked.']
    for r in data['records']:
        lines.extend(['',f"Appointment letter {r['reference']} — {r['status']}",f"{r['role']} | {r['institution']}",f"Recorded activation: {r['activated_at']} | Issued: {r['issued_at']} | Version: {r['version']}"])
    for r in data['portfolio']:
        lines.extend(['',f"{r['role']} | {r['institution']} | {r['state']}",f"Recorded activation: {r['activated_at']}"])
        if r['recorded_service_intervals'] is None:lines.append('Service intervals require review; duration unavailable.')
        else:
            for p in r['recorded_service_intervals']:lines.append(f"Recorded interval: {p['start']} — {p['end']}")
            lines.append(f"Recorded elapsed service: {r['recorded_service_seconds']} seconds (not hours worked)")
    if data['portfolio_truncated']:lines.append('Older appointment history is not included; contact support for review.')
    return '\n'.join(lines)+'\n'


def owner_payload():
    appointments=[]
    for row in Appointment.objects.filter(state='active').select_related('user','university').order_by('-pk')[:100]:
        if active(row):appointments.append({'id':row.pk,'account':row.user.email,'role':row.role,'institution':row.university.name,'digest':snapshot_digest(snapshot(row))})
    records=Credential.objects.filter(appointment__isnull=False,curriculum_version=VERSION).order_by('-pk')[:100]
    return {'appointment_credential_candidates':appointments,'appointment_credential_records':records}
