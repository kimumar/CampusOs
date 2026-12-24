"""Existing Ambassador Programme's free membership path. No financial writes."""
from django.db import transaction
from django.utils import timezone
from cwic.models import AcademicMembership, University
from cwic.access056 import allowed
from .business_m09 import audit, owner, verified_student
from .models import CommunityAmbassadorCohortM48A as Cohort, CommunityAmbassadorMembershipM48A as Membership, StudentUser
from .remote_enforcement_m11_r36 import pending_required
from .community_ambassador_rules_m48a import CONSENT_VERSION,CONSENT_TEXT,CONSENT_SHA256,validate_cohort,validate_consent,membership_action,validate_lifecycle,COMMUNITY_ROLES

OPEN=('active','suspended')

def _current_student(user, *, lock=False, joining=False):
    qs=StudentUser.objects.select_for_update() if lock else StudentUser.objects
    current=qs.get(pk=user.pk)
    if not verified_student(current) or not allowed(current,'account'):raise PermissionError('Current student account required')
    if joining and pending_required(current,{'terms','privacy'}):raise PermissionError('Review current published policies first')
    return current

def _binding(user,lock=False):
    qs=AcademicMembership.objects.select_for_update() if lock else AcademicMembership.objects
    return qs.filter(user=user,verified=True).first()

def _current(user,lock=False):
    qs=Membership.objects.select_for_update() if lock else Membership.objects
    return qs.filter(user=user,state__in=OPEN).first()

@transaction.atomic
def configure(actor,university_id,region,capacity,enabled,reason,expected_revision):
    owner(actor,lock=True);region,capacity,enabled,reason=validate_cohort(region,capacity,enabled,reason)
    if type(university_id) is not int or university_id<1 or type(expected_revision) is not int or expected_revision<0:raise ValueError('Invalid cohort selection')
    university=University.objects.select_for_update().get(pk=university_id)
    row=Cohort.objects.select_for_update().filter(university=university).first()
    if expected_revision!=(row.revision if row else 0):raise ValueError('Cohort changed; refresh')
    if row and Membership.objects.filter(cohort=row,state__in=OPEN).count()>capacity:raise ValueError('Capacity below existing membership count')
    if row is None:row=Cohort.objects.create(university=university,region=region,capacity=capacity,enabled=enabled,changed_by=actor)
    else:
        row.region=region;row.capacity=capacity;row.enabled=enabled;row.revision+=1;row.changed_by=actor;row.save(update_fields=['region','capacity','enabled','revision','changed_by','updated_at'])
    audit('community_cohort_configured',{'cohort':row.pk,'actor':str(actor.pk),'region':region,'capacity':capacity,'enabled':enabled,'revision':row.revision,'reason':reason})
    return row

@transaction.atomic
def join(user,version,digest,accepted):
    validate_consent(version,digest,accepted);user=_current_student(user,lock=True,joining=True)
    binding=_binding(user,lock=True)
    if binding is None:raise ValueError('Current verified institution required')
    university=binding.unit.university_id
    cohort=Cohort.objects.select_for_update().filter(university_id=university).first()
    current=_current(user,lock=True)
    if Membership.objects.filter(user=user,state='alumni').exists():raise ValueError('Alumni membership is not eligible for student enrolment')
    if cohort is None:raise ValueError('Community enrolment unavailable')
    same=current is None or (current.cohort_id==cohort.pk and current.academic_unit_id==binding.unit_id)
    count=Membership.objects.filter(cohort=cohort,state__in=OPEN).count()
    decision=membership_action(same_institution=same,enabled=cohort.enabled,state=current.state if current else None,count=count,capacity=cohort.capacity)
    if decision=='existing':
        if current.consent_version!=version or current.consent_sha256!=digest:raise ValueError('Previous consent changed; review membership')
        return current
    row=Membership.objects.create(user=user,cohort=cohort,academic_unit_id=binding.unit_id,consent_version=version,consent_sha256=digest,consent_text=CONSENT_TEXT)
    audit('community_membership_joined',{'membership':row.pk,'account':str(user.pk),'cohort':cohort.pk,'consent_version':version,'consent_sha256':digest})
    return row

@transaction.atomic
def leave(user):
    user=_current_student(user,lock=True);row=_current(user,lock=True)
    if row is None:return None
    if row.state=='suspended':raise ValueError('Suspended membership requires owner review before departure or reinstatement')
    prior=(row.role,row.role_scope);row.state='withdrawn';row.ended_at=timezone.now();row.role='';row.role_scope='';row.revision+=1;row.save(update_fields=['state','ended_at','role','role_scope','revision'])
    audit('community_membership_withdrawn',{'membership':row.pk,'account':str(user.pk),'cohort':row.cohort_id,'previous_role':prior});return row

@transaction.atomic
def suspend(actor,membership_id,reason):
    owner(actor,lock=True)
    if type(membership_id) is not int or not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Membership and reason required')
    user_id=Membership.objects.values_list('user_id',flat=True).get(pk=membership_id)
    StudentUser.objects.select_for_update().get(pk=user_id)
    row=Membership.objects.select_for_update().get(pk=membership_id,state='active');prior=(row.role,row.role_scope);row.state='suspended';row.ended_at=timezone.now();row.role='';row.role_scope='';row.revision+=1;row.save(update_fields=['state','ended_at','role','role_scope','revision'])
    audit('community_membership_suspended',{'membership':row.pk,'actor':str(actor.pk),'reason':reason.strip(),'previous_role':prior});return row

def _eligible(user,binding,cohort,row):
    return bool(verified_student(user) and allowed(user,'account') and binding and cohort and row and cohort.enabled and row.cohort_id==cohort.pk and row.academic_unit_id==binding.unit_id and cohort.university_id==binding.unit.university_id and row.consent_version==CONSENT_VERSION and row.consent_sha256==CONSENT_SHA256 and not pending_required(user,{'terms','privacy'}))

def close_changed_binding_locked(user,binding,reason):
    """Official academic scope changes release the old community seat.

    An active member can explicitly re-enrol in a new enabled cohort. An
    existing disciplinary suspension is retained and must never be
    bypassed by a school or department transfer. Historical credentials
    and any founding or independent financial liabilities are untouched.
    """
    row=_current(user,lock=True)
    if row is None or row.state!='active':return False
    if binding.verified and binding.unit_id==row.academic_unit_id and binding.unit.university_id==row.cohort.university_id:return False
    prior=(row.role,row.role_scope);row.state='withdrawn';row.role='';row.role_scope=''
    row.ended_at=timezone.now();row.revision+=1
    row.save(update_fields=['state','role','role_scope','ended_at','revision'])
    audit('community_academic_scope_closed',{'membership':row.pk,'account':str(user.pk),'cohort':row.cohort_id,'previous_role':prior,'revision':row.revision,'reason':reason})
    return True


@transaction.atomic
def lifecycle(actor,membership_id,action,expected_revision,reason,role='',scope=''):
    owner(actor,lock=True)
    if type(membership_id) is not int or membership_id<1:raise ValueError('Membership required')
    user_id,cohort_id=Membership.objects.values_list('user_id','cohort_id').get(pk=membership_id)
    user=StudentUser.objects.select_for_update().get(pk=user_id)
    binding=_binding(user,lock=True);cohort=Cohort.objects.select_for_update().get(pk=cohort_id)
    row=Membership.objects.select_for_update().get(pk=membership_id,user=user,cohort=cohort)
    eligible=_eligible(user,binding,cohort,row)
    state,role,scope=validate_lifecycle(row.state,action,row.revision,expected_revision,reason,role,scope,eligible)
    # Role seats are independent of founding seats; serialize all changes per cohort.
    if role:
        seats=Membership.objects.filter(cohort=cohort,state='active',role=role,role_scope=scope).exclude(pk=row.pk)
        if scope=='department':seats=seats.filter(academic_unit_id=row.academic_unit_id)
        if seats.exists():raise ValueError('Role occupied; clear the existing seat before reassignment')
    prior={'state':row.state,'role':row.role,'scope':row.role_scope}
    row.state=state;row.role=role;row.role_scope=scope;row.revision+=1
    row.ended_at=None if state=='active' else timezone.now();row.save(update_fields=['state','role','role_scope','revision','ended_at'])
    audit('community_lifecycle_changed',{'membership':row.pk,'actor':str(actor.pk),'prior':prior,'state':state,'role':role,'scope':scope,'revision':row.revision,'reason':reason.strip()});return row


def student_payload(user):
    user=_current_student(user);binding=_binding(user);row=_current(user)
    if row is None:row=Membership.objects.filter(user=user,state='alumni').order_by('-pk').first()
    cohort=Cohort.objects.filter(university_id=binding.unit.university_id).first() if binding else None
    eligible=bool(row and row.state=='active' and _eligible(user,binding,cohort,row))
    can_join=bool(row is None and cohort and cohort.enabled and Membership.objects.filter(cohort=cohort,state__in=OPEN).count()<cohort.capacity and not pending_required(user,{'terms','privacy'}))
    from .community_training_m48b import training_payload
    from .founding_training_m48b import current_appointment
    appointment=current_appointment(user,binding)
    training=training_payload(row) if eligible else []
    if appointment:training+=training_payload(appointment=appointment)
    from .recruitment_m12 import student_application
    from .community_credential_m48b import private_payload
    from .appointment_credential_m48b import private_payload as appointment_payload
    from .community_outreach_m48c import student_payload as outreach_payload
    from cwic.access056 import decisions
    from .community_ambassador_rules_m48a import professional_routes
    professional=professional_routes(decisions(user))
    return {'consent':{'version':CONSENT_VERSION,'sha256':CONSENT_SHA256,'text':CONSENT_TEXT},'institution_verified':binding is not None,'university':binding.unit.university.name if binding else None,'cohort_open':bool(cohort and cohort.enabled),'can_join':can_join,'membership':None if row is None else {'id':row.pk,'state':row.state,'university':row.cohort.university.name,'department':row.academic_unit.department.name,'role':row.role if eligible else '', 'role_scope':row.role_scope if eligible else '', 'joined_at':row.joined_at.isoformat(),'currently_eligible':eligible,'can_leave':row.state=='active'},'training':training,'founding':student_application(user),'training_credentials':private_payload(user),'appointment_credentials':appointment_payload(user),'outreach':outreach_payload(user),'professional_routes':professional}

def owner_payload(before=None):
    from django.db.models import Count,Q
    from .community_credential_m48b import owner_records
    from .community_training_rules_m48b import MODULES,digest
    from .models import CommunityTrainingProgressM48B as Progress
    if before is not None and (type(before) is not int or before<1):raise ValueError('Invalid membership page')
    query=Membership.objects.select_related('cohort__university','academic_unit__department','user').order_by('-pk')
    if before is not None:query=query.filter(pk__lt=before)
    rows=list(query[:101]);members=rows[:100];ids=[m.pk for m in members]
    completed={}
    for row in Progress.objects.filter(membership_id__in=ids,module__in=MODULES,content_sha256__in=[digest(m) for m in MODULES],last_score=3,completed_at__isnull=False).values('membership_id','module','content_sha256'):
        if row['content_sha256']==digest(row['module']):completed.setdefault(row['membership_id'],set()).add(row['module'])
    return {'community_cohorts':Cohort.objects.select_related('university').annotate(open_count=Count('memberships',filter=Q(memberships__state__in=OPEN))).order_by('university__name')[:1000], 'community_members':members, 'community_roles':COMMUNITY_ROLES,'community_next_before':members[-1].pk if len(rows)>100 else None,'community_training_ready':{k for k,v in completed.items() if v==set(MODULES)},'community_training_records':owner_records(members)}
