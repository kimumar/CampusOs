"""M09–M15 planning and appointment services. No financial posting or access grant.
All proposed financial changes remain isolated until provider/ledger integration.
"""
import hashlib
import uuid
from django.db import transaction
from django.utils import timezone
from cwic.models import AcademicMembership, University
from cwic.services import record_event
from .models import (BusinessPolicyM09, CampusBusinessSettings, AmbassadorAppointmentM12,
                     CommercialLeadM15, StudentUser)
from .business_rules_m09 import defaults, validate, ROLES, COMMERCIAL, integer, percent, PROGRAMME_KEYS


def owner(actor, *, lock=False):
    if not (actor.is_active and actor.is_staff and actor.is_superuser): raise PermissionError('Owner required')
    if lock:
        if not transaction.get_connection().in_atomic_block:raise PermissionError('Owner write requires transaction')
        from cwic.owner_mfa055d import current_privilege
        current=current_privilege(actor,lock=True)
        if current is None or not current.is_staff or not current.is_superuser:raise PermissionError('Owner authority changed')


def audit(kind, payload):
    record_event(key='m09-m15:'+uuid.uuid4().hex,kind='business.'+kind,payload=payload)


def current(at=None):
    from .policy_runtime_m09 import resolve
    return resolve(at)


@transaction.atomic
def publish(actor,config,reason,expected,effective_at=None):
    """Publish planning policy, not billing price or financial authorization."""
    owner(actor);config=validate(config)
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Change reason required')
    CampusBusinessSettings.current()
    CampusBusinessSettings.objects.select_for_update().get(pk=1)
    from .models import ProviderPriceChangeM10
    active,_=current()
    if active:
        from cwic.models import DomainEvent
        key=f'm10-google-legacy-migration:{active.pk}'
        if DomainEvent.objects.filter(key=key).exists() and not DomainEvent.objects.filter(key__in=(key+':requested',key+':retired')).exists():
            raise ValueError('Unresolved Google legacy migration intent; review provider history first')
    from .provider_prices_m10 import manual_readback_row
    if (ProviderPriceChangeM10.objects.filter(state='applying').exists() or
            (active and any(not manual_readback_row(r) for r in
                ProviderPriceChangeM10.objects.filter(policy=active,state__in=('review','failed'))))):
        raise ValueError('Provider write outcome unresolved; reconcile before publishing another policy')
    latest=BusinessPolicyM09.objects.order_by('-pk').first()
    if type(expected) is not int or expected!=(latest.pk if latest else 0):raise ValueError('Policy changed; reload before publishing')
    now=timezone.now();effective_at=effective_at or now
    if timezone.is_naive(effective_at) or (latest and effective_at<latest.effective_at):raise ValueError('Effective date precedes latest revision')
    row=BusinessPolicyM09.objects.create(configuration=config,actor=actor,reason=reason.strip(),effective_at=effective_at,previous=latest)
    if effective_at<=now:
        business=CampusBusinessSettings.objects.select_for_update().get(pk=1)
        if (not config['new_sales_enabled'] or
                (business.monthly_intro_price_ngn*100,business.monthly_price_ngn*100)!=(config['intro_price_kobo'],config['monthly_price_kobo'])):
            business.monthly_sales_enabled=False
            business.save(update_fields=['monthly_sales_enabled'])
    from .policy_runtime_m09 import enqueue
    consumers=enqueue(row)
    audit('planning_policy_published',{'policy':row.pk,'actor':str(actor.pk),'previous':expected,'consumer_syncs_queued':consumers})
    return row


def verified_student(user):
    return user.is_active and user.email_verified and not user.is_staff and not user.is_superuser


def designated_ambassador(user):
    """Owner-issued current appointment, not subscription or recruitment interest.

    Invitations must be visible so the selected student can accept the agreement.
    Suspended/ended appointments and applications alone do not grant the centre.
    Existing reward and application records are retained by their original services.
    """
    return verified_student(user) and AmbassadorAppointmentM12.objects.filter(
        user=user, state__in=('invited', 'accepted', 'active'),
    ).exists()


def institution_eligible(row):
    return verified_student(row.user) and AcademicMembership.objects.filter(user_id=row.user_id,verified=True,unit__university_id=row.university_id).exists()


@transaction.atomic
def appoint(actor,user_id,role,agreement):
    owner(actor,lock=True)
    if role not in ROLES or not isinstance(agreement,str) or not 1<=len(agreement.strip())<=10000:raise ValueError('Role and agreement required')
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    user=StudentUser.objects.select_for_update().get(pk=user_id)
    from .recruitment_m12 import alumni,selected_candidates
    if not verified_student(user) or alumni(user):raise ValueError('Verified non-alumni student required')
    member=AcademicMembership.objects.select_for_update().get(user=user,verified=True)
    # Registry IDs are canonical; age requires independent owner evidence review.
    university=University.objects.select_for_update().get(pk=member.unit.university_id)
    version,p=current()
    if university.pk not in p['founding_university_ids']:raise ValueError('University is not in the approved founding registry list')
    open_states=['invited','accepted','active','suspended']
    if AmbassadorAppointmentM12.objects.filter(cohort='lagos-founding',state__in=open_states).count()>=p['founding_positions']:raise ValueError('Cohort capacity reached')
    per_university=max(1,p['founding_positions']//max(1,len(p['founding_university_ids'])))
    if AmbassadorAppointmentM12.objects.filter(university=university,cohort='lagos-founding',state__in=open_states).count()>=per_university:raise ValueError('University founding cohort capacity reached')
    if AmbassadorAppointmentM12.objects.filter(university=university,cohort='lagos-founding',role=role,state__in=open_states).exists():raise ValueError('This university founding position is already occupied')
    if AmbassadorAppointmentM12.objects.filter(user=user,state__in=['invited','accepted','active','suspended']).exists():raise ValueError('Account already appointed')
    # A reviewed selection cannot be silently displaced by a manual invitation.
    pending=selected_candidates()
    if pending.filter(university=university,preferred_role=role).exclude(user=user).exists():raise ValueError('Seat reserved by another reviewed selection')
    if pending.filter(user=user).exclude(university=university,preferred_role=role).exists():raise ValueError('Invitation does not match reviewed selection')
    remaining=pending.exclude(user=user)
    if AmbassadorAppointmentM12.objects.filter(cohort='lagos-founding',state__in=open_states).count()+remaining.count()>=p['founding_positions']:raise ValueError('Founding capacity reserved')
    if AmbassadorAppointmentM12.objects.filter(university=university,cohort='lagos-founding',state__in=open_states).count()+remaining.filter(university=university).count()>=per_university:raise ValueError('University founding capacity reserved')
    text=agreement.strip();digest=hashlib.sha256(text.encode()).hexdigest()
    row=AmbassadorAppointmentM12.objects.create(user=user,university=university,role=role,agreement_text=text,agreement_digest=digest,appointed_by=actor,policy=version)
    audit('appointment_invited',{'appointment':row.pk,'actor':str(actor.pk),'university':university.pk,'role':role})
    return row


@transaction.atomic
def respond(user,pk,digest):
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    user=StudentUser.objects.select_for_update().get(pk=user.pk)
    from .recruitment_m12 import alumni
    if alumni(user):raise ValueError('Alumni appointment unavailable')
    row=AmbassadorAppointmentM12.objects.select_for_update().select_related('user').get(pk=pk,user=user)
    if row.state not in ('invited','accepted') or not institution_eligible(row) or digest!=row.agreement_digest:raise ValueError('Invitation or agreement unavailable')
    if row.state=='invited':
        row.state='accepted';row.accepted_at=timezone.now();row.save(update_fields=['state','accepted_at'])
        audit('appointment_accepted',{'appointment':row.pk,'account':str(user.pk),'agreement_sha256':digest})
    return row


@transaction.atomic
def end(actor,pk):
    owner(actor)
    from .ambassador_lifecycle_m12 import transition
    return transition(actor,pk,'end','Owner ended appointment')


@transaction.atomic
def submit_lead(user,pk,title,category,description,net,*,policy_revision=None):
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    from .policy_invalidation_m09_r33 import revision
    if policy_revision is not None and policy_revision!=revision():raise ValueError('Financial policy changed; review current terms')
    row=AmbassadorAppointmentM12.objects.select_for_update().select_related('user').get(pk=pk,user=user,state__in=['accepted','active'])
    if not institution_eligible(row) or (row.state=='active' and (not row.service_until or row.service_until<=timezone.now())):raise ValueError('Verified appointment required')
    if category not in COMMERCIAL or not isinstance(title,str) or not 1<=len(title.strip())<=160 or not isinstance(description,str) or not 1<=len(description.strip())<=2000:raise ValueError('Invalid commercial lead')
    integer(net,1,10**12)
    title=title.strip();description=description.strip()
    if CommercialLeadM15.objects.filter(appointment=row,title__iexact=title,category=category).exclude(state='rejected').exists():raise ValueError('Duplicate lead')
    version,p=current()
    lead=CommercialLeadM15.objects.create(appointment=row,title=title,category=category,description=description,proposed_net_kobo=net,policy=version,rate_bps=p['commercial_bps'][category])
    audit('commercial_lead_submitted',{'lead':lead.pk,'appointment':row.pk})
    return lead


@transaction.atomic
def review_lead(actor,pk,decision,note):
    owner(actor);CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    if decision not in ('reviewed','rejected') or not isinstance(note,str) or not 1<=len(note.strip())<=240:raise ValueError('Review reason required')
    row=CommercialLeadM15.objects.select_for_update().get(pk=pk,state='submitted')
    row.state=decision;row.reviewed_by=actor;row.reviewed_at=timezone.now();row.review_note=note.strip();row.save(update_fields=['state','reviewed_by','reviewed_at','review_note'])
    audit('commercial_lead_reviewed',{'lead':row.pk,'actor':str(actor.pk),'decision':decision})


def appointment_payload(user):
    rows=AmbassadorAppointmentM12.objects.filter(user=user).select_related('university','user').order_by('-pk')[:50]
    version,p=current()
    from .commercial_collection_m15 import liability
    from .personal_policy_m13 import public_terms
    from .business_rules_m09 import commission
    from .withdrawal_policy_m14 import active_minimum
    from .dashboard_sync_m16 import account_snapshot
    _,minimum=active_minimum()
    dashboard=account_snapshot(user)
    programmes=dashboard['financial_programmes']
    reward_wallet=dashboard['wallet']
    reward_wallet['withdrawals_enabled']=programmes['unified_withdrawals']
    policy_preview=None
    if any(r.state in ('accepted','active','suspended') for r in rows):
        policy_preview={'version':version.pk if version else None,'campus_share_bps':0,'annual_profit_share_bps':0,'monthly_university_net_profit_bps':2500,'monthly_university_pool_active':False,'personal_max_kobo':sum(commission(p,i,True) for i in range(1,121)),'achievement_tiers':p['achievement_tiers'],'planning_only':True}
    from .business_acquisition_m26a import campaign_commissions_for
    return {'personal_terms':public_terms(user),'commercial_liability':liability(user),'planning_policy_preview':policy_preview,'minimum_payout_kobo':minimum,'financial_activation':any(programmes.values()),'financial_programmes':programmes,'reward_wallet':reward_wallet,'reward_ledger':dashboard['reward_ledger'],'dashboard_sync':dashboard,'policy_version':dashboard['policy_version'],'campaign_commissions':campaign_commissions_for(user),'appointments':[{'id':r.pk,'university':r.university.name,'role':r.role,'cohort':r.cohort,'state':r.state,'agreement':r.agreement_text,'agreement_sha256':r.agreement_digest,'institution_eligible':institution_eligible(r),'service_until':r.service_until,'activated_at':r.activated_at,'agreement_policy_version':r.policy_id,'service_active':r.state=='active' and bool(r.service_until and r.service_until>timezone.now()) and institution_eligible(r)} for r in rows], 'commercial_leads':[{'id':l.pk,'title':l.title,'category':l.category,'state':l.state,'proposed_net_kobo':l.proposed_net_kobo,'illustrative_commission_kobo':percent(l.proposed_net_kobo,l.rate_bps),'review_note':l.review_note} for l in CommercialLeadM15.objects.filter(appointment__user=user).order_by('-pk')[:100]]}


def accounting_preview(start,end,reserve):
    """Actual journal report, explicitly not a distributable-profit determination."""
    from cwic.finance054 import statements
    from cwic.models import FinanceClose
    from .business_rules_m09 import profit
    from .financial_core_rules_m14 import legacy_pool_period
    integer(reserve)
    if start is None or end is None or timezone.is_naive(start) or timezone.is_naive(end) or not start<end<=timezone.now():raise ValueError('Invalid period')
    report=statements(start,end);version,p=current(end)
    income=report['income_statement'];close=FinanceClose.objects.filter(pk=1).first()
    # Surplus alone is insufficient: new obligations, unpaid tax, reserves and
    # legal review still require reconciliation. No cash entries are created.
    return {**income,'unmatched_statement_count':report['statement_unmatched_count'],
            'consistent_snapshot':report['consistent_database_snapshot'],
            'closed_period':bool(close and close.closed_before and close.closed_before>=end),
            'additional_reserve_kobo':reserve,'illustrative_pool_kobo':profit(p,income['surplus_kobo']-reserve)['pool_kobo'] if legacy_pool_period(end,end=True) else 0,
            'policy_version':version.pk if version else None,'payable':False}


# Only the authenticated Owner Control publication endpoint calls this entry.
# Existing low-level planning publication remains available for migration/tests;
# it is not an alternative owner-facing editor.
@transaction.atomic
def publish_owner_configuration(actor,config,reason,expected,effective_at=None,*,_scheduled_id=None,_price_only=False):
    """Atomically advance prospective terms of previously authorized programmes.

    Existing bindings, agreements, ledger entries and withdrawal reservations
    are intentionally immutable. No inactive programme is enabled by publication.
    """
    from .business_forms_m09 import LOCKED_PRICING
    from .business_rules_m09 import programme_values
    from .models import (PersonalPolicyActivationM13, WithdrawalMinimumActivationM14,
                         RewardProgrammeActivationM14)
    from .personal_policy_m13 import available as personal_available
    from .personal_policy_rules_m13 import supported_policy
    from .financial_core_m14 import PROGRAMMES, _gate
    from .withdrawal_policy_m14 import active_minimum
    owner(actor);config=validate(config)
    CampusBusinessSettings.current()
    business=CampusBusinessSettings.objects.select_for_update().get(pk=1)
    latest=BusinessPolicyM09.objects.order_by('-pk').first()
    if type(expected) is not int or expected!=(latest.pk if latest else 0):raise ValueError('Policy changed; reload')
    from .scheduled_policy_m09_r31 import pending,schedule
    queued=pending()
    if queued and queued.pk!=_scheduled_id:raise ValueError('Resolve scheduled owner policy first')
    if _scheduled_id is not None and (not queued or queued.pk!=_scheduled_id):raise ValueError('Invalid scheduled publication')
    if effective_at is not None:
        if _price_only:raise ValueError('Price changes must use the immediate provider-review workflow')
        if _scheduled_id is not None:raise ValueError('Cannot reschedule due activation')
        return schedule(actor,config,reason,expected,effective_at)
    old,p=current()
    if latest and (not old or latest.pk!=old.pk):raise ValueError('Future policy pending; resolve before changing owner configuration')
    price_changed=any(config[k]!=p[k] for k in LOCKED_PRICING)
    if price_changed and not _price_only:raise ValueError('Use the dedicated provider-confirmed subscription pricing editor')
    if _price_only:
        from .google_shared_pricing_r46 import verify_price_change
        verify_price_change(actor,p,config,business)
    from .models import ProviderPriceChangeM10
    provider_rows=list(ProviderPriceChangeM10.objects.filter(policy=old)) if old else []
    from .provider_prices_m10 import manual_readback_row,configured_catalogues
    if any((r.requested_intro_kobo,r.requested_monthly_kobo)!=(p['intro_price_kobo'],p['monthly_price_kobo']) or
        (r.state not in ('confirmed','migration_requested') and not manual_readback_row(r)) for r in provider_rows):
        raise ValueError('Incomplete provider write operation; resolve before publishing another policy')
    # A read-only gateway mismatch is not a second authority over independent
    # reward settings. Carry the sales hold into the new policy and require fresh
    # readback; do not copy a confirmation from a different policy revision.
    provider_names=configured_catalogues() | {r.provider for r in provider_rows}
    now=timezone.now()
    # Validate personal reward economics even before enabling any cash programme.
    supported_policy(config)
    changed={k for k in config if config[k]!=p[k]}
    reward_keys=PROGRAMME_KEYS
    advances=[]
    from .financial_core_rules_m14 import legacy_pool_period
    for programme in sorted(PROGRAMMES):
        if programme in ('campus', 'profit') and not legacy_pool_period(now):
            continue
        rows=RewardProgrammeActivationM14.objects.select_for_update().filter(programme=programme)
        if changed.intersection(reward_keys[programme]) and rows.filter(effective_at__gt=now).exists():raise ValueError('Future reward activation pending; resolve before publishing')
        active=rows.filter(effective_at__lte=now,created_at__lte=now).order_by('-effective_at','-pk').first()
        if active and active.enabled and programme_values(active.policy.configuration,programme)!=programme_values(config,programme):
            if rows.filter(effective_at__gt=now).exists():raise ValueError('Future reward activation pending; resolve before publishing')
            _gate()
            if programme=='unified_withdrawals':
                from django.conf import settings
                if not getattr(settings,'CW_STUDENT_WITHDRAWALS_ENABLED',False) or getattr(settings,'CW_STUDENT_CASH_REFERRALS','disabled') not in ('all','plus'):
                    raise ValueError('Existing withdrawal and cash-referral gates must remain enabled')
            advances.append(programme)
    personal=PersonalPolicyActivationM13.objects.select_for_update().order_by('-pk').first()
    personal_changed=bool(changed.intersection(reward_keys['personal_ledger']) or (personal and programme_values(personal.policy.configuration,'personal_ledger')!=programme_values(config,'personal_ledger')))
    from django.conf import settings
    cash_enabled=getattr(settings,'CW_STUDENT_CASH_REFERRALS','disabled') in ('all','plus')
    if personal_changed and (personal or cash_enabled) and not personal_available():
        raise ValueError('Personal reward prerequisites unavailable; no policy was changed')
    advance_personal=personal_changed and personal_available()
    old_minimum,minimum=active_minimum()
    # Publication is itself an explicit, audited owner approval of the minimum.
    advance_minimum='minimum_payout_kobo' in changed or config['minimum_payout_kobo']!=minimum
    row=publish(actor,config,reason,expected,now)
    for provider in sorted(provider_names):
        ProviderPriceChangeM10.objects.create(policy=row,provider=provider,actor=actor,
            reason='Manual gateway configuration readback',state='prepared',
            before_snapshot={'manual_readback_only':True},
            requested_intro_kobo=config['intro_price_kobo'],requested_monthly_kobo=config['monthly_price_kobo'])
    if provider_names:
        business.monthly_sales_enabled=False;business.save(update_fields=['monthly_sales_enabled'])
    if _price_only:
        if not provider_names:raise ValueError('No configured provider catalogue for a price change')
        from .google_shared_pricing_r46 import record_pending
        record_pending(row,provider_names)
    if advance_personal:
        PersonalPolicyActivationM13.objects.create(policy=row,actor=actor,reason=reason.strip())
    if advance_minimum:
        WithdrawalMinimumActivationM14.objects.create(policy=row,actor=actor,reason=reason.strip(),minimum_kobo=config['minimum_payout_kobo'])
    for programme in advances:
        RewardProgrammeActivationM14.objects.create(programme=programme,policy=row,enabled=True,effective_at=now,actor=actor,reason=reason.strip())
    from .policy_runtime_m09 import sync_pending, verify_publication
    sync=sync_pending(now=timezone.now())
    if sync['review']:
        raise ValueError('Policy consumer synchronization failed; publication rolled back')
    verify_publication(row,allow_pending_price=_price_only)
    audit('owner_configuration_prospective_activation',{'policy':row.pk,'changed_fields':sorted(changed),'programmes':advances,'personal':advance_personal,'withdrawal_minimum':advance_minimum,'money_moved':False})
    return row
