"""Owner-authorized service access, isolated from payments and historic courtesy.
A time-bound service grant does not establish any cash reward entitlement.
"""
from django.db import transaction
from django.utils import timezone
from .models import AmbassadorAppointmentM12,CampusBusinessSettings,StudentUser
from .business_m09 import owner,audit,institution_eligible
from .ambassador_lifecycle_rules_m12 import next_state

@transaction.atomic
def transition(actor,pk,action,reason,until=None):
    owner(actor,lock=True)
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Reason required')
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    user_id=AmbassadorAppointmentM12.objects.values_list('user_id',flat=True).get(pk=pk)
    user=StudentUser.objects.select_for_update().get(pk=user_id)
    row=AmbassadorAppointmentM12.objects.select_for_update().get(pk=pk,user=user)
    prior_service=row.service_until
    now=timezone.now();state=next_state(row.state,action,now,until)
    if row.state=='ended':return row
    if state=='active':
        # Historical unbound invitations cannot silently acquire a binding policy.
        from .recruitment_m12 import alumni
        if not row.accepted_at or row.policy_id is None or alumni(user) or not institution_eligible(row):raise ValueError('Accepted, policy-bound eligible appointment required')
        from .commercial_m01 import pending_checkout,competing_subscription
        # Ignore only the appointment's own projected grant during conflict inspection.
        old_grant=user.ambassador_until
        try:
            if old_grant==prior_service:user.ambassador_until=None
            conflict=pending_checkout(user) or any(competing_subscription(user,provider=p) for p in ('paystack','google','opay'))
        finally:
            user.ambassador_until=old_grant
        if conflict:
            # Existing courtesy or payment conflicts need review; do not change them.
            raise ValueError('Resolve existing access or subscription conflict before service grant')
        if action=='renew' and row.service_until and until<=row.service_until:raise ValueError('Renewal must extend the current expiry')
        row.activated_at=row.activated_at or now;row.service_until=until
    elif state=='ended':row.ended_at=now
    prior=row.state;row.state=state;row.save(update_fields=['state','activated_at','service_until','ended_at'])
    from .ambassador_roster_m12 import update_period
    update_period(row,now)
    if state=='active':
        user.ambassador_until=until;user.save(update_fields=['ambassador_until'])
    elif user.ambassador_until==prior_service:
        user.ambassador_until=None;user.save(update_fields=['ambassador_until'])
    audit('appointment_service_transition',{'appointment':row.pk,'actor':str(actor.pk),'from':prior,'to':state,'reason':reason.strip(),'until':until.isoformat() if until else None,'policy':row.policy_id})
    return row


def suspend_ineligible_locked(user,reason):
    """Called under singleton/user locks by official membership transition.
    Preserve historical appointments and independent paid/complimentary rights.
    """
    row=AmbassadorAppointmentM12.objects.select_for_update().filter(user=user,state__in=('invited','accepted','active')).first()
    if row is None or institution_eligible(row):return False
    if row.state=='invited':
        row.state='ended';row.ended_at=timezone.now()
        row.save(update_fields=['state','ended_at'])
        audit('appointment_membership_invitation_closed',{'appointment':row.pk,'account':str(user.pk),'reason':reason,'policy':row.policy_id})
        return True
    from .ambassador_roster_m12 import close_period
    close_period(row,timezone.now())
    row.state='suspended';row.save(update_fields=['state'])
    if user.ambassador_until==row.service_until:
        user.ambassador_until=None;user.save(update_fields=['ambassador_until'])
    audit('appointment_membership_suspended',{'appointment':row.pk,'account':str(user.pk),'reason':reason,'policy':row.policy_id})
    return True

@transaction.atomic
def graduate_member(actor,membership_id,expected_revision,reason):
    """Owner-reviewed graduation coordinates separate community and founding roles.

    Close existing appointment through its own lifecycle, not through free
    enrolment logic. The transaction preserves financial records and grants
    unrelated to that appointment; replay/stale revisions fail before ending.
    """
    from .community_ambassador_m48a import lifecycle
    from .models import CommunityAmbassadorMembershipM48A
    owner(actor,lock=True)
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    user_id=CommunityAmbassadorMembershipM48A.objects.values_list('user_id',flat=True).get(pk=membership_id)
    user=StudentUser.objects.select_for_update().get(pk=user_id)
    member=lifecycle(actor,membership_id,'alumni',expected_revision,reason)
    founding=AmbassadorAppointmentM12.objects.select_for_update().filter(
        user=user,state__in=('invited','accepted','active','suspended')).first()
    if founding:
        transition(actor,founding.pk,'end','Alumni: '+reason.strip()[:232])
    return member
