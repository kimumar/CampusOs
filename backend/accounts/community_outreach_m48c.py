"""Use existing community authorization, Growth Board and DomainEvent audit.
No automatic campaign creation, attribution, financial or entitlement writes.
"""
import secrets
from django.db import transaction
from django.db.models import Q,Count
from django.utils import timezone
from . import community_ambassador_m48a as community
from .models import CommunityOutreachEventM48C as Event,CommunityOutreachAttendanceM48C as Attendance,GrowthCampaignM03 as Campaign,StudentUser
from .community_outreach_rules_m48c import TEMPLATES,CONSENT,CONSENT_DIGEST,proposal,transition,visible,checkin,text


def eligible(member,user,binding,cohort,scope):
    return bool(member.state=='active' and community._eligible(user,binding,cohort,member) and (scope=='department' or scope=='campus' and member.role_scope=='campus' and member.role))

@transaction.atomic
def propose(user,kind,scope,title,venue,starts,ends,capacity):
    user=community._current_student(user,lock=True,joining=True);binding=community._binding(user,lock=True)
    if not binding:raise PermissionError('Verified academic membership required')
    cohort=community.Cohort.objects.select_for_update().get(university_id=binding.unit.university_id)
    member=community._current(user,lock=True)
    if not member or not eligible(member,user,binding,cohort,scope):raise PermissionError('Current eligible community membership required')
    now=timezone.now();title,venue=proposal(kind,scope,title,venue,starts,ends,capacity,now,bool(member.role_scope=='campus' and member.role))
    if Event.objects.filter(membership=member,state__in=['proposed','approved'],ends_at__gt=now).count()>=5:raise ValueError('Too many open proposals')
    if Event.objects.filter(membership=member,kind=kind,scope=scope,title=title,venue=venue,starts_at=starts,ends_at=ends,state__in=['proposed','approved']).exists():raise ValueError('Duplicate event proposal')
    row=Event.objects.create(membership=member,kind=kind,scope=scope,title=title,venue=venue,starts_at=starts,ends_at=ends,capacity=capacity)
    community.audit('community_outreach_proposed',{'event':row.pk,'membership':member.pk,'kind':kind,'scope':scope});return row


def _locked(event_id,viewer_id=None):
    if type(event_id) is not int or event_id<1:raise ValueError('Event required')
    mid,uid,cid=Event.objects.values_list('membership_id','membership__user_id','membership__cohort_id').get(pk=event_id)
    ids={uid} if viewer_id is None else {uid,viewer_id}
    users={u.pk:u for u in StudentUser.objects.select_for_update().filter(pk__in=ids).order_by('pk')}
    if set(users)!=ids:raise PermissionError('Account unavailable')
    bindings={i:community._binding(users[i],lock=True) for i in sorted(ids)}
    cohort=community.Cohort.objects.select_for_update().get(pk=cid);member=community.Membership.objects.select_for_update().get(pk=mid,user_id=uid,cohort=cohort)
    event=Event.objects.select_for_update().get(pk=event_id,membership=member)
    return event,member,cohort,users,bindings,uid

@transaction.atomic
def review(actor,event_id,action,expected_revision,reason,campaign_id=None):
    community.owner(actor,lock=True);reason=text(reason,240)
    row,member,cohort,users,bindings,uid=_locked(event_id);now=timezone.now()
    state=transition(row.state,action,row.revision,expected_revision,row.starts_at,now,eligible(member,users[uid],bindings[uid],cohort,row.scope))
    if campaign_id is not None:
        if state!='approved' or type(campaign_id) is not int:raise ValueError('Campaign may only be linked at approval')
        from .growth_campaigns_m03 import eligible as campaign_eligible
        campaign=Campaign.objects.select_for_update().get(pk=campaign_id,promoter_id=uid,unit_id=member.academic_unit_id,role='ambassador',state='active',accepted_at__isnull=False,expires_at__gte=row.ends_at)
        if not campaign_eligible(campaign,now):raise ValueError('Current matching approved campaign required')
        row.campaign=campaign
    row.state=state;row.revision+=1;row.checkin_token=secrets.token_hex(16) if state=='approved' else '';row.reviewed_by=actor;row.reviewed_at=now;row.review_reason=reason
    row.save(update_fields=['state','revision','checkin_token','reviewed_by','reviewed_at','review_reason','campaign'])
    community.audit('community_outreach_reviewed',{'event':row.pk,'state':state,'actor':str(actor.pk),'reason':reason,'campaign':row.campaign_id});return row

@transaction.atomic
def attend(user,event_id,provided,consent,accepted):
    row,member,cohort,users,bindings,uid=_locked(event_id,user.pk)
    current=community._current_student(users[user.pk],lock=True,joining=True);binding=bindings[current.pk];now=timezone.now()
    permitted=bool(binding and visible(row.scope,cohort.university_id,member.academic_unit_id,binding.unit.university_id,binding.unit_id) and eligible(member,users[uid],bindings[uid],cohort,row.scope))
    old=Attendance.objects.filter(event=row,user=current).first()
    decision=checkin(state=row.state,start=row.starts_at,end=row.ends_at,now=now,eligible=permitted,token=row.checkin_token,provided=provided,consent=consent,accepted=accepted,existing=old is not None,count=Attendance.objects.filter(event=row).count(),capacity=row.capacity)
    if decision=='existing':return old
    result=Attendance.objects.create(event=row,user=current,consent_sha256=CONSENT_DIGEST)
    community.audit('community_outreach_checkin',{'event':row.pk,'account':str(current.pk)});return result

@transaction.atomic
def withdraw(user,event_id):
    user=community._current_student(user,lock=True)
    if type(event_id) is not int or event_id<1:raise ValueError('Event required')
    # Removal is account-scoped even if eligibility or event status later changes.
    removed,_=Attendance.objects.filter(event_id=event_id,user=user).delete()
    if removed:community.audit('community_outreach_checkin_removed',{'event':event_id,'account':str(user.pk)})


def student_payload(user):
    binding=community._binding(user);member=community._current(user);cohort=community.Cohort.objects.filter(university_id=binding.unit.university_id).first() if binding else None;now=timezone.now()
    can_propose=bool(member and cohort and eligible(member,user,binding,cohort,'department'))
    base=Event.objects.select_related('membership__cohort','membership__user','membership__academic_unit').order_by('-starts_at','-pk')
    own=list(base.filter(membership__user=user)[:30]);checked=list(base.filter(attendance__user=user)[:30]);available=[]
    if binding:
        available=list(base.filter(state='approved',ends_at__gt=now,membership__cohort__university_id=binding.unit.university_id).filter(Q(scope='campus')|Q(scope='department',membership__academic_unit_id=binding.unit_id))[:50])
    result=[];seen=set()
    for row in own+checked+available:
        if row.pk in seen:continue
        seen.add(row.pk);m=row.membership;owner=m.user_id==user.pk;checked_in=Attendance.objects.filter(event=row,user=user).exists()
        current=eligible(m,m.user,community._binding(m.user),m.cohort,row.scope)
        scoped=bool(binding and visible(row.scope,m.cohort.university_id,m.academic_unit_id,binding.unit.university_id,binding.unit_id))
        if not owner and not checked_in and not (current and scoped):continue
        result.append({'id':row.pk,'kind':row.kind,'title':row.title,'venue':row.venue if scoped or owner else None,'scope':row.scope,'starts_at':row.starts_at.isoformat(),'ends_at':row.ends_at.isoformat(),'state':row.state,'agenda':TEMPLATES[row.kind][1],'owned':owner,'checked_in':checked_in,'can_checkin':bool(current and scoped and row.state=='approved' and row.starts_at<=now<row.ends_at and not checked_in),'checkin_code':row.checkin_token if owner and current and row.state=='approved' and row.ends_at>now else None,'checkin_count':Attendance.objects.filter(event=row).count() if owner else None})
    return {'templates':[{'id':k,'title':v[0],'agenda':v[1]} for k,v in TEMPLATES.items()],'consent':CONSENT,'consent_sha256':CONSENT_DIGEST,'can_propose':can_propose,'can_campus':bool(can_propose and member.role_scope=='campus' and member.role),'events':result}


def owner_payload():
    return Event.objects.select_related('membership__cohort__university','membership__academic_unit__department','campaign').annotate(checkin_count=Count('attendance')).order_by('-pk')[:100]
