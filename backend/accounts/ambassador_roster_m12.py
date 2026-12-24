"""Prospective appointment history, atomic replacements and continuous eligibility.
No retrospective financial eligibility is inferred from old invitations.
"""
from django.db import transaction
from django.db.models import Exists,OuterRef,Q
from django.utils import timezone
from cwic.models import AcademicMembership
from .models import (AmbassadorAppointmentM12,AmbassadorApplicationM12,AmbassadorRosterChangeM12,
                     AmbassadorServicePeriodM12,CampusBusinessSettings,StudentUser)
from .business_m09 import owner,audit,appoint,institution_eligible
from .roster_rules_m12 import close_boundary,roster_change


def close_period(row,now):
    period=AmbassadorServicePeriodM12.objects.select_for_update().filter(appointment=row,closed_at__isnull=True).first()
    if period:
        period.closed_at=close_boundary(period.starts_at,period.expires_at,now)
        period.save(update_fields=['closed_at'])


def update_period(row,now):
    close_period(row,now)
    if row.state=='active':
        AmbassadorServicePeriodM12.objects.create(appointment=row,starts_at=now,expires_at=row.service_until)


@transaction.atomic
def change(actor,pk,new_user,role,agreement,kind,reason):
    owner(actor,lock=True)
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Change reason required')
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    old=AmbassadorAppointmentM12.objects.select_for_update().get(pk=pk)
    if old.state not in ('accepted','active','suspended','ended') or AmbassadorRosterChangeM12.objects.filter(previous=old).exists():raise ValueError('Appointment cannot be replaced')
    user=StudentUser.objects.select_for_update().get(pk=new_user)
    member=AcademicMembership.objects.select_for_update().get(user=user,verified=True)
    roster_change(kind,old.user_id,user.pk,old.university_id,member.unit.university_id,old.role,role)
    if kind=='replacement' and not AmbassadorApplicationM12.objects.filter(user=user,university_id=old.university_id,preferred_role=old.role,state__in=['selected','reserve'],age_reviewed=True).exists():raise ValueError('Screened same-role replacement required')
    from .ambassador_lifecycle_m12 import transition
    if old.state!='ended':transition(actor,old.pk,'end',reason)
    new=appoint(actor,user.pk,role,agreement)
    link=AmbassadorRosterChangeM12.objects.create(previous=old,successor=new,actor=actor,kind=kind,reason=reason.strip())
    if kind=='replacement':
        app=AmbassadorApplicationM12.objects.select_for_update().filter(user=user,university_id=old.university_id,state='reserve',age_reviewed=True).order_by('created_at','pk').first()
        if app:app.state='selected';app.save(update_fields=['state'])
    audit('roster_changed',{'change':link.pk,'previous':old.pk,'successor':new.pk,'kind':kind})
    return new


@transaction.atomic
def invite_selected(actor,application_id,role,agreement):
    owner(actor,lock=True);CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    app=AmbassadorApplicationM12.objects.select_for_update().get(pk=application_id,state='selected',age_reviewed=True)
    if role!=app.preferred_role:raise ValueError('Invitation role must match the reviewed selection')
    if not AcademicMembership.objects.filter(user_id=app.user_id,verified=True,unit__university_id=app.university_id).exists():raise ValueError('Selected membership changed')
    if AmbassadorAppointmentM12.objects.filter(user_id=app.user_id).exists():raise ValueError('Use roster replacement/transfer for existing appointments')
    row=appoint(actor,app.user_id,role,agreement)
    audit('selected_application_invited',{'application':app.pk,'appointment':row.pk,'actor':str(actor.pk)})
    return row


@transaction.atomic
def supervise_one(pk):
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    ident=AmbassadorAppointmentM12.objects.values_list('user_id',flat=True).get(pk=pk)
    user=StudentUser.objects.select_for_update().get(pk=ident)
    row=AmbassadorAppointmentM12.objects.select_for_update().select_related('user').get(pk=pk)
    now=timezone.now()
    if row.state!='active' or (row.service_until and row.service_until>now and institution_eligible(row)):return False
    close_period(row,now);row.state='suspended';row.save(update_fields=['state'])
    if user.ambassador_until==row.service_until:
        user.ambassador_until=None;user.save(update_fields=['ambassador_until'])
    audit('appointment_supervision_suspended',{'appointment':row.pk,'reason':'expired_or_ineligible','policy':row.policy_id})
    return True


def supervise(limit=100):
    if type(limit) is not int or not 1<=limit<=500:raise ValueError('Invalid batch size')
    eligible=AcademicMembership.objects.filter(user_id=OuterRef('user_id'),verified=True,unit__university_id=OuterRef('university_id'))
    rows=AmbassadorAppointmentM12.objects.filter(state='active').annotate(eligible=Exists(eligible)).filter(Q(service_until__isnull=True)|Q(service_until__lte=timezone.now())|Q(eligible=False)|Q(user__is_active=False)|Q(user__email_verified=False)|Q(user__is_staff=True)|Q(user__is_superuser=True)).order_by('pk')
    ids=list(rows.values_list('pk',flat=True)[:limit]);count=0
    for pk in ids:
        from .worker_run056y import checkpoint
        checkpoint();count+=int(supervise_one(pk))
    return {'checked':len(ids),'suspended':count,'money_moved':False}


@transaction.atomic
def replace_with_reserve(actor,appointment_id,agreement,reason):
    """Owner-approved promotion of the oldest screened same-campus/same-role reserve."""
    owner(actor,lock=True)
    if not isinstance(agreement,str) or not 1<=len(agreement.strip())<=10000:raise ValueError('New signed ambassador agreement required')
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    old=AmbassadorAppointmentM12.objects.select_for_update().get(pk=appointment_id)
    if old.state not in ('suspended','ended','accepted'):raise ValueError('Only a non-active or suspended seat can be replaced')
    from .business_m09 import current
    _,policy=current()
    per_uni=(policy['reserve_positions']+max(1,len(policy['founding_university_ids']))-1)//max(1,len(policy['founding_university_ids']))
    if not per_uni or AmbassadorApplicationM12.objects.filter(state='reserve').count()>policy['reserve_positions']:raise ValueError('Reserve policy capacity exceeded; review manually')
    app=AmbassadorApplicationM12.objects.select_for_update().filter(university_id=old.university_id,preferred_role=old.role,state='reserve',age_reviewed=True).order_by('created_at','pk').first()
    if not app:raise ValueError('No screened reserve candidate is available for this university position')
    if not AcademicMembership.objects.filter(user_id=app.user_id,verified=True,unit__university_id=old.university_id).exists():raise ValueError('Reserve candidate institution verification is no longer valid')
    if AmbassadorAppointmentM12.objects.filter(user_id=app.user_id,state__in=('invited','accepted','active','suspended')).exists():raise ValueError('Reserve candidate already holds an appointment')
    if AmbassadorApplicationM12.objects.filter(university_id=old.university_id,state='reserve',age_reviewed=True).count()>per_uni:raise ValueError('Reserve cohort exceeds the approved per-university capacity; review manually')
    new=change(actor,old.pk,app.user_id,old.role,agreement,'replacement',reason)
    audit('reserve_candidate_promoted',{'application':app.pk,'previous_appointment':old.pk,'successor_appointment':new.pk,'university':old.university_id,'role':old.role})
    return new


def vacancy_report():
    from .business_m09 import current
    from .business_m09 import ROLES
    _,policy=current();out=[]
    for university_id in policy['founding_university_ids']:
        for role in ROLES:
            slots=AmbassadorAppointmentM12.objects.filter(university_id=university_id,cohort='lagos-founding',role=role).order_by('-pk')
            rows=list(slots.exclude(state='ended')[:1]) or list(slots[:1])
            current_row=rows[0] if rows else None
            current_binding=AcademicMembership.objects.filter(user_id=OuterRef('user_id'),verified=True,unit__university_id=university_id)
            existing=AmbassadorAppointmentM12.objects.filter(user_id=OuterRef('user_id'),state__in=('invited','accepted','active','suspended'))
            reserves=AmbassadorApplicationM12.objects.filter(university_id=university_id,preferred_role=role,state='reserve',age_reviewed=True,user__is_active=True,user__email_verified=True,user__is_staff=False,user__is_superuser=False).filter(Exists(current_binding),~Exists(existing)).count()
            state=current_row.state if current_row else 'vacant'
            out.append({'university_id':university_id,'role':role,'appointment_id':current_row.pk if current_row else None,'state':state,'reserve_candidates':reserves,'replacement_available':bool(current_row and state in ('suspended','ended','accepted') and reserves>0 and policy['reserve_positions']>0)})
    return out
