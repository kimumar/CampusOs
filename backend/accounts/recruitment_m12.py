"""Consent-based recruitment and owner screening, never an entitlement grant."""
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone
from cwic.models import AcademicMembership
from .models import AmbassadorApplicationM12, AmbassadorAppointmentM12, CommunityAmbassadorMembershipM48A, CampusBusinessSettings, StudentUser
from .business_m09 import current,owner,audit,verified_student
from .business_rules_m09 import ROLES,integer

TRANSITIONS={'submitted':{'shortlisted','rejected'},'shortlisted':{'reserve','selected','rejected'},'reserve':{'selected','rejected'},'selected':{'rejected'},'rejected':set(),'withdrawn':set()}


OPEN_APPOINTMENTS=('invited','accepted','active','suspended')

def selected_candidates():
    """A selected application reserves a seat until invited, replaced or ended.

    Preserve historic selection records; an ended designation no longer reserves
    a recruitment slot. Never re-open an existing historic application.
    """
    ap=AmbassadorAppointmentM12.objects.filter(user_id=OuterRef('user_id'))
    return AmbassadorApplicationM12.objects.filter(state='selected').filter(~Exists(ap))

def occupied_candidates():
    return AmbassadorAppointmentM12.objects.filter(state__in=OPEN_APPOINTMENTS)

def alumni(user):
    return CommunityAmbassadorMembershipM48A.objects.filter(user=user,state='alumni').exists()

def lock():
    CampusBusinessSettings.current()
    CampusBusinessSettings.objects.select_for_update().get(pk=1)


@transaction.atomic
def apply(user,role,motivation,adult_attestation):
    lock();user=StudentUser.objects.select_for_update().get(pk=user.pk)
    if not verified_student(user) or alumni(user) or adult_attestation is not True:raise ValueError('Verified adult student declaration required')
    if role not in ROLES or not isinstance(motivation,str) or not 1<=len(motivation.strip())<=2000:raise ValueError('Valid role and motivation required')
    member=AcademicMembership.objects.select_for_update().get(user=user,verified=True)
    _,p=current()
    if member.unit.university_id not in p['founding_university_ids']:raise ValueError('Institution not open for founding recruitment')
    if AmbassadorApplicationM12.objects.filter(user=user).exists():raise ValueError('Application already recorded')
    row=AmbassadorApplicationM12.objects.create(user=user,university_id=member.unit.university_id,preferred_role=role,motivation=motivation.strip())
    audit('application_submitted',{'application':row.pk,'account':str(user.pk),'adult_self_declaration':True})
    return row


@transaction.atomic
def review(actor,pk,decision,score,note,age_reviewed):
    owner(actor,lock=True);lock()
    user_id=AmbassadorApplicationM12.objects.values_list('user_id',flat=True).get(pk=pk)
    user=StudentUser.objects.select_for_update().get(pk=user_id)
    row=AmbassadorApplicationM12.objects.select_for_update().get(pk=pk,user=user)
    if decision not in TRANSITIONS[row.state]:raise ValueError('Invalid screening transition')
    if row.state=='selected' and AmbassadorAppointmentM12.objects.filter(user=user).exists():
        raise ValueError('An invited candidate must use the appointment lifecycle')
    integer(score,0,100)
    if not isinstance(note,str) or not 1<=len(note.strip())<=240 or type(age_reviewed) is not bool:raise ValueError('Review evidence required')
    if decision in ('reserve','selected'):
        if not age_reviewed or not verified_student(user) or alumni(user) or not AcademicMembership.objects.filter(user_id=row.user_id,verified=True,unit__university_id=row.university_id).exists():raise ValueError('Independent age and membership review required')
        _,p=current()
        if row.university_id not in p['founding_university_ids']:raise ValueError('Institution not eligible')
        universities=max(1,len(p['founding_university_ids']))
        if decision=='reserve':
            capacity=(p['reserve_positions']+universities-1)//universities
            if AmbassadorApplicationM12.objects.filter(state='reserve').count()>=p['reserve_positions']:raise ValueError('Total reserve capacity reached')
            if AmbassadorApplicationM12.objects.filter(university_id=row.university_id,state='reserve').count()>=capacity:raise ValueError('University reserve capacity reached')
        else:
            capacity=max(1,p['founding_positions']//universities)
            occupied=occupied_candidates()
            selected=selected_candidates()
            if selected.count()+occupied.count()>=p['founding_positions']:raise ValueError('Total founding selection capacity reached')
            if selected.filter(university_id=row.university_id).count()+occupied.filter(university_id=row.university_id).count()>=capacity:raise ValueError('University founding capacity reached')
            if selected.filter(university_id=row.university_id,preferred_role=row.preferred_role).exclude(pk=row.pk).exists() or occupied.filter(university_id=row.university_id,role=row.preferred_role).exists():raise ValueError('This university position already has a selected candidate')
    prior=row.state;row.state=decision;row.score=score;row.review_note=note.strip();row.age_reviewed=age_reviewed;row.reviewed_by=actor;row.reviewed_at=timezone.now()
    row.save(update_fields=['state','score','review_note','age_reviewed','reviewed_by','reviewed_at'])
    audit('application_reviewed',{'application':pk,'actor':str(actor.pk),'from':prior,'to':decision,'score':score,'age_reviewed':age_reviewed})
    return row


@transaction.atomic
def withdraw(user,pk):
    lock();row=AmbassadorApplicationM12.objects.select_for_update().get(pk=pk,user=user)
    if row.state not in ('submitted','shortlisted','reserve'):raise ValueError('Application cannot be withdrawn in this state')
    row.state='withdrawn';row.save(update_fields=['state']);audit('application_withdrawn',{'application':pk,'account':str(user.pk)})


def student_application(user):
    row=AmbassadorApplicationM12.objects.filter(user=user).select_related('university').first()
    _,p=current()
    eligible=verified_student(user) and not alumni(user) and AcademicMembership.objects.filter(user=user,verified=True,unit__university_id__in=p['founding_university_ids']).exists()
    return {'can_apply':eligible and row is None,'application':None if row is None else {'id':row.pk,'university':row.university.name,'preferred_role':row.preferred_role,'state':row.state}}
