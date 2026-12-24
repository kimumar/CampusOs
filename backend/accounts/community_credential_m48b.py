"""Owner-issued training record, consented public verification, private account access."""
import secrets,time,ipaddress
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.urls import reverse
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from . import community_ambassador_m48a as community
from .models import StudentUser,CommunityTrainingCredentialM48B as Credential,CommunityTrainingProgressM48B as Progress
from .community_training_rules_m48b import VERSION,MODULES,digest
from .community_credential_rules_m48b import PUBLIC_CONSENT,CONSENT_DIGEST,curriculum_digest,completed_snapshot,valid_token,check_share,recognition_badge,MODULE_RECORD_VERSION,module_snapshot,module_digest
from .throttle_store_r95 import reserve_sliding,ThrottleUnavailable


def _reason(reason):
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Review reason required')
    return reason.strip()

def _snapshot(membership):
    rows=Progress.objects.filter(membership=membership,module__in=MODULES,content_sha256__in=[digest(m) for m in MODULES],completed_at__isnull=False).values('module','content_sha256','last_score','completed_at')
    return completed_snapshot([{**r,'completed_at':r['completed_at'].isoformat()} for r in rows])

@transaction.atomic
def issue(actor,membership_id,expected_revision,reason):
    community.owner(actor,lock=True);reason=_reason(reason)
    if type(membership_id) is not int or type(expected_revision) is not int:raise ValueError('Valid reviewed membership required')
    user_id=community.Membership.objects.values_list('user_id',flat=True).get(pk=membership_id)
    user=StudentUser.objects.select_for_update().get(pk=user_id)
    if not community.verified_student(user):raise PermissionError('Verified account required')
    member=community.Membership.objects.select_for_update().get(pk=membership_id,user=user)
    if member.revision!=expected_revision:raise ValueError('Membership changed; refresh')
    snapshot=_snapshot(member);bundle=curriculum_digest()
    prior=Credential.objects.select_for_update().filter(membership=member,curriculum_sha256=bundle).order_by('-pk').first()
    if prior and not prior.revoked_at:return prior
    row=Credential.objects.create(membership=member,curriculum_version=VERSION,curriculum_sha256=bundle,institution_label=member.cohort.university.name,completed_modules=snapshot,issued_by=actor,issue_reason=reason,supersedes=prior)
    community.audit('community_training_credential_issued',{'credential':str(row.reference),'membership':member.pk,'actor':str(actor.pk),'curriculum_sha256':bundle,'reason':reason,'supersedes':str(prior.reference) if prior else None});return row

@transaction.atomic
def revoke(actor,credential_id,expected_revision,reason):
    community.owner(actor,lock=True);reason=_reason(reason)
    if type(credential_id) is not int or type(expected_revision) is not int:raise ValueError('Valid reviewed record required')
    member_id,appointment_user_id=Credential.objects.values_list('membership__user_id','appointment__user_id').get(pk=credential_id)
    user_id=member_id if member_id is not None else appointment_user_id
    StudentUser.objects.select_for_update().get(pk=user_id)
    row=Credential.objects.select_for_update().get(pk=credential_id)
    if row.revision!=expected_revision or row.revoked_at:raise ValueError('Record changed; refresh')
    row.revoked_at=timezone.now();row.revoked_by=actor;row.revoke_reason=reason;row.revision+=1
    row.save(update_fields=['revoked_at','revoked_by','revoke_reason','revision'])
    community.audit('community_training_credential_revoked',{'credential':str(row.reference),'actor':str(actor.pk),'reason':reason});return row

@transaction.atomic
def share(user,credential_id,expected_revision,enabled,consent_sha256):
    user=community._current_student(user,lock=True,joining=enabled is True)
    if type(credential_id) is not int:raise ValueError('Record required')
    # Resolve ownership without locking nullable joins (PostgreSQL rejects FOR UPDATE on them).
    owned_id=Credential.objects.filter(Q(membership__user=user)|Q(appointment__user=user)).values_list('pk',flat=True).get(pk=credential_id)
    row=Credential.objects.select_for_update().get(pk=owned_id)
    is_letter=row.appointment_id and row.curriculum_version=='AMB1-appointment-v1'
    if is_letter:
        from . import appointment_credential_m48b as appointment
        if enabled is True and (consent_sha256!=appointment.CONSENT_DIGEST or appointment.status(row)!='valid'):
            raise ValueError('Current appointment and exact sharing consent required')
        # The shared revision/consent validator receives its existing canonical digest only after category-specific consent was checked.
        consent_sha256=CONSENT_DIGEST if enabled is True else consent_sha256
    check_share(enabled,consent_sha256,bool(row.revoked_at),row.revision,expected_revision)
    if enabled==bool(row.public_token):return row
    row.public_token=secrets.token_hex(24) if enabled else None;row.public_consent_at=timezone.now() if enabled else None;row.revision+=1
    row.save(update_fields=['public_token','public_consent_at','revision'])
    community.audit('community_training_credential_sharing',{'credential':str(row.reference),'account':str(user.pk),'enabled':enabled,'consent_sha256':(appointment.CONSENT_DIGEST if is_letter else CONSENT_DIGEST) if enabled else None});return row


def private_payload(user):
    rows=Credential.objects.filter(Q(membership__user=user)|Q(appointment__user=user)).exclude(curriculum_version='AMB1-appointment-v1').order_by('-pk')[:50]
    return {'consent':PUBLIC_CONSENT,'consent_sha256':CONSENT_DIGEST,'records':[{'id':r.pk,'reference':str(r.reference),'institution':r.institution_label,'version':r.curriculum_version,'record_kind':'module' if r.curriculum_version==MODULE_RECORD_VERSION else 'curriculum','issued_at':r.issued_at.isoformat(),'modules':r.completed_modules,'recognition_badge':recognition_badge(r.curriculum_version,r.curriculum_sha256,r.completed_modules,bool(r.revoked_at)),'status':'revoked' if r.revoked_at else 'valid','revision':r.revision,'verify_path':reverse('cw_community_training_verify_m48b',kwargs={'token':r.public_token}) if r.public_token else None} for r in rows]}


def owner_records(memberships):
    ids=[m.pk for m in memberships];rows=Credential.objects.filter(membership_id__in=ids).select_related('membership').order_by('-pk')[:200]
    return rows

@never_cache
@require_GET
def public_verify(request,token):
    # Reuse the durable throttle. Unknown/disabled tokens have the same response.
    if not request.is_secure():return HttpResponse('HTTPS required.',status=403)
    try:
        try:ip=str(ipaddress.ip_address(request.META.get('REMOTE_ADDR','')))
        except ValueError:ip='unknown'
        ok,_,wait=reserve_sliding('community-training-verify:'+ip,time.time(),60,20)
        if ok:ok,_,wait=reserve_sliding('community-training-verify:global',time.time(),60,500)
        if not ok:
            response=HttpResponse('Verification rate limit reached.',status=429);response['Retry-After']=str(max(1,int(wait)));return response
    except ThrottleUnavailable:return HttpResponse('Verification temporarily unavailable.',status=503)
    row=Credential.objects.filter(public_token=token,public_consent_at__isnull=False).first() if valid_token(token) else None
    details=None if row is None else {'reference':str(row.reference),'institution':row.institution_label,'version':row.curriculum_version,'issued_at':row.issued_at,'status':'Revoked' if row.revoked_at else 'Valid'}
    if row is not None and row.appointment_id and row.curriculum_version=='AMB1-appointment-v1':
        from .appointment_credential_m48b import status
        details.update(kind='appointment',role=row.appointment_snapshot.get('role') if isinstance(row.appointment_snapshot,dict) else None,activated_at=row.appointment_snapshot.get('activated_at') if isinstance(row.appointment_snapshot,dict) else None,status={'valid':'Valid','revoked':'Revoked','inactive':'Inactive','review_required':'Review required'}[status(row)])
    response=render(request,'accounts/community_training_verify_m48b.html',{'record':details},status=200 if row else 404)
    response['Referrer-Policy']='no-referrer';response['X-Robots-Tag']='noindex, nofollow';return response


@transaction.atomic
def issue_optional(actor,kind,subject_id,module,expected_digest,reason):
    """Issue a selected module (or an explicitly requested full founding track).
    Membership, appointment, compensation and access are never changed.
    """
    community.owner(actor,lock=True);reason=_reason(reason)
    if kind not in ('community','founding') or type(subject_id) is not int or subject_id<1:raise ValueError('Valid training subject required')
    if not isinstance(module,str) or (module!='all' and module not in MODULES):raise ValueError('Unknown module')
    bundle=curriculum_digest() if module=='all' else module_digest(module)
    if expected_digest!=bundle:raise ValueError('Curriculum changed; refresh')
    if kind=='community':
        uid=community.Membership.objects.values_list('user_id',flat=True).get(pk=subject_id)
    else:
        from .founding_training_m48b import Appointment,current_appointment
        uid=Appointment.objects.values_list('user_id',flat=True).get(pk=subject_id)
    user=StudentUser.objects.select_for_update().get(pk=uid)
    user=community._current_student(user,joining=True)
    binding=community._binding(user,lock=True)
    if binding is None:raise PermissionError('Current institution required')
    member=app=None
    if kind=='community':
        cohort=community.Cohort.objects.select_for_update().filter(university_id=binding.unit.university_id).first()
        member=community._current(user,lock=True)
        if not member or member.pk!=subject_id or member.state!='active' or not community._eligible(user,binding,cohort,member):raise PermissionError('Current eligible membership required')
        institution=member.cohort.university.name
    else:
        app=current_appointment(user,binding,lock=True)
        if app is None or app.pk!=subject_id:raise PermissionError('Current accepted or active appointment required')
        institution=app.university.name
    modules=list(MODULES) if module=='all' else [module]
    qs=Progress.objects.filter(membership=member,appointment=app,module__in=modules,content_sha256__in=[digest(m) for m in modules],completed_at__isnull=False).values('module','content_sha256','last_score','completed_at')
    records=[{**r,'completed_at':r['completed_at'].isoformat()} for r in qs]
    snapshot=completed_snapshot(records) if module=='all' else module_snapshot(records,module)
    previous=Credential.objects.select_for_update().filter(membership=member,appointment=app,curriculum_sha256=bundle).order_by('-pk').first()
    if previous and not previous.revoked_at:return previous
    record=Credential.objects.create(membership=member,appointment=app,curriculum_version=VERSION if module=='all' else MODULE_RECORD_VERSION,curriculum_sha256=bundle,institution_label=institution,completed_modules=snapshot,issued_by=actor,issue_reason=reason,supersedes=previous)
    community.audit('community_training_credential_issued',{'credential':str(record.reference),'membership':member.pk if member else None,'appointment':app.pk if app else None,'actor':str(actor.pk),'curriculum_sha256':bundle,'reason':reason,'supersedes':str(previous.reference) if previous else None});return record


def optional_candidates(members):
    """Bounded existing owner page: only exact completed evidence, rechecked on issue."""
    from .founding_training_m48b import Appointment
    candidates=[]
    def project(kind,subject,user,rows):
        by={r['module'] for r in rows if r['module'] in MODULES and r['content_sha256']==digest(r['module'])}
        for m in MODULES:
            if m in by:candidates.append({'kind':kind,'subject':subject.pk,'account':user.email,'module':m,'title':MODULES[m][0],'digest':module_digest(m)})
        if kind=='founding' and by==set(MODULES):candidates.append({'kind':kind,'subject':subject.pk,'account':user.email,'module':'all','title':'Full optional curriculum','digest':curriculum_digest()})
    active=[m for m in members if m.state=='active']
    rows=Progress.objects.filter(membership_id__in=[m.pk for m in active],completed_at__isnull=False,last_score=3,module__in=MODULES,content_sha256__in=[digest(m) for m in MODULES]).values('membership_id','module','content_sha256')
    by={}
    for r in rows:by.setdefault(r['membership_id'],[]).append(r)
    for m in active:project('community',m,m.user,by.get(m.pk,[]))
    apps=list(Appointment.objects.filter(state__in=('accepted','active')).select_related('user').order_by('-pk')[:100])
    rows=Progress.objects.filter(appointment_id__in=[a.pk for a in apps],completed_at__isnull=False,last_score=3,module__in=MODULES,content_sha256__in=[digest(m) for m in MODULES]).values('appointment_id','module','content_sha256')
    by={}
    for r in rows:by.setdefault(r['appointment_id'],[]).append(r)
    for app in apps:project('founding',app,app.user,by.get(app.pk,[]))
    records=Credential.objects.filter(appointment__isnull=False).exclude(curriculum_version='AMB1-appointment-v1').order_by('-pk')[:200]
    return {'optional_training_candidates':candidates,'founding_training_records':records}
