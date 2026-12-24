"""Owner-only, deterministic read tools. One typed investigation per request.
No generated SQL, model invocation, provider network calls, writes or raw student content.
"""
import json
from time import monotonic
from pathlib import Path
from datetime import timedelta, datetime
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import connection, transaction, DatabaseError
from django.db.models import Count, Sum, Q, F, BigIntegerField
from django.utils import timezone
from .executive_rules_r175 import (TOOLS, Denied, parse, owner_allowed, envelope,
    numeric_fields, status, MAX_CAMPAIGNS, MAX_EVIDENCE_ROWS)
from . import models as a


def bounded(qs, maximum=MAX_EVIDENCE_ROWS):
    # Avoid unbounded materialization by expensive legacy services. Counts are SQL aggregates.
    if qs.order_by().values('pk')[:maximum+1].count()>maximum:
        raise Denied('Recorded evidence exceeds this investigation bound; use the existing owner report')


def current_policy(now):
    from .policy_runtime_m09 import prospective_display
    local=a.CampusBusinessSettings.objects.filter(pk=1).first() or a.CampusBusinessSettings()
    row,config,display=prospective_display(local,now)
    return row,config,display


def knowledge(req,now):
    from .owner_navigation056 import available
    from .commercial_availability_m27c import current
    from .listing_service_r163 import current_rate
    row,p,display=current_policy(now)
    data=json.loads(Path(__file__).with_name('executive_knowledge_r175.json').read_text(encoding='utf-8'))
    data['supervision_revision']='R179'
    data['approved_intelligence_scope']={'model':'qwen3.5:4b-q4_K_M','generation':'disabled pending replacement acceptance','support':'SUP01–06; supervision source in R179, student chat pending M28–M29','optimizations':'OPT01–05 approved; recurring operational signals in R179, personal features pending M28','cost_ceiling_kobo':500000,'paid_fallback':False}
    data['effective_policy']={'revision':row.pk if row else None,'effective_at':row.effective_at.isoformat() if row else None,
        'values':{k:v for k,v in p.items() if k!='founding_university_ids'},'monthly_sales_available':display.monthly_sales_enabled}
    revision,switches=current(); data['commercial_switches']={'revision':revision,'values':switches}
    revision,rate=current_rate();data['listing_rate']={'revision':revision,'values':numeric_fields(rate,('amount_kobo','duration_days','days','daily_frequency','frequency'))}
    data['boards']=[{'key':b.key,'title':b.title,'group':b.group,'related':list(b.related)} for b in available(settings.CWIC_CANDIDATE_ENABLED,settings.CW_OWNER_MFA_REQUIRED,settings.CW_TRUST_ENABLED)]
    data['read_tools']=[{'key':k,'label':v.label,'source':v.source} for k,v in TOOLS.items()]
    return data,('Source and approved policy knowledge; runtime, provider and future UI acceptance not inferred.',),'recorded'


def finance(req,now):
    from cwic.finance053 import financial_report
    from cwic.finance_health056 import diagnostics
    from .financial_core_m14 import ledger_dashboard
    from cwic.models import JournalLine
    bounded(a.RewardLedgerEntryM14.objects.all());bounded(a.RewardRecoveryM14.objects.all())
    bounded(JournalLine.objects.all(),50000)
    report=financial_report(now-timedelta(days=req.days),now)
    fields=('debit_kobo','credit_kobo','balanced','revenue_kobo','expenses_kobo','surplus_kobo','assets_kobo','liabilities_kobo','equity_before_earnings_kobo')
    result={'window_days':req.days,'period':numeric_fields(report['period'],fields),'closing':numeric_fields(report['closing'],fields),
            'unclassified_account_count':len(report['closing']['unclassified_accounts']),
            'ledger_categories':{k:numeric_fields(v,('entries','accrued_kobo','reversed_kobo','net_kobo','receivable_assigned_kobo','receivable_recovered_kobo','receivable_outstanding_kobo')) for k,v in ledger_dashboard().items()},
            'reconciliation_exceptions':numeric_fields(diagnostics(),('unallocated_bank_receipts_count','unallocated_bank_debits_count','unallocated_bank_receipts_kobo','unallocated_bank_debits_kobo','bank_lines_with_conflicting_match_routes','invalid_journal_entries','payments_with_excess_recorded_reversals','recorded_provider_clearing_net_kobo','verified_without_date','missing_or_invalid_service_interval','missing_receipt_journal','missing_commission_journal','paid_rewards_missing_date','reversal_entitlement_review','reversal_missing_journal','reversal_unmatched_allocation','reversal_conflicting_allocation','provider_cases_review','open_payout_approvals'))}
    return result,('Recorded journal only; not audited bank balance or payout authority. Closing amounts are cumulative; period amounts use selected window.',),'recorded'


def subscriptions(req,now):
    from .conversion_analytics_r174 import retention
    from .growth_intelligence056 import renewal_observations
    row,p,display=current_policy(now)
    base=a.StudentUser.objects.filter(is_staff=False,is_superuser=False,is_active=True,email_verified=True)
    verified=a.SubscriptionPayment.objects.filter(verified=True,verified_at__gte=now-timedelta(days=req.days),verified_at__lte=now,user__is_staff=False)
    data={'window_days':req.days,'active_verified_accounts':base.count(),'paid_expiry_active':base.filter(paid_until__gt=now).count(),
        'google_expiry_active':base.filter(google_paid_until__gt=now).count(),'sponsored_expiry_active':base.filter(sponsored_until__gt=now).count(),
        'lifetime_complimentary':base.filter(complimentary_lifetime=True).count(),'verified_payment_records':verified.count(),
        'recorded_gross_kobo':int((verified.aggregate(n=Sum('amount_ngn'))['n'] or 0)*100),'intro_price_kobo':p['intro_price_kobo'],'monthly_price_kobo':p['monthly_price_kobo'],'monthly_sales_available':display.monthly_sales_enabled,
        'retention':numeric_fields(retention(now,read_only=True),('available','mature_verified_intro','observed_follow_on','unverifiable','window_days','grace_days')),
        'interval_continuation':[{'plan':k,'mature_intervals':n,'continued':c} for k,n,c,_ in renewal_observations({'window':str(req.days)},now)]}
    return data,('Access counts may overlap; not unique Plus count. Gross records before reversals/fees; continuation is a recorded observation, not prediction.',),'recorded'


def ambassadors(req,now):
    from .financial_core_m14 import ledger_dashboard
    bounded(a.RewardLedgerEntryM14.objects.all());bounded(a.RewardRecoveryM14.objects.all());bounded(a.AmbassadorAppointmentM12.objects.all())
    from .business_m09 import institution_eligible
    active=sum(bool(institution_eligible(r)) for r in a.AmbassadorAppointmentM12.objects.filter(state='active',service_until__gt=now).select_related('user','university'))
    data={'active_eligible_ambassadors':active,'applications':a.AmbassadorApplicationM12.objects.count(),'student_referral_attributions':a.StudentReferralAttribution.objects.count(),'partner_attributions':a.ReferralAttribution.objects.count(),
          'ledger':{k:numeric_fields(v,('entries','accrued_kobo','reversed_kobo','net_kobo','receivable_outstanding_kobo')) for k,v in ledger_dashboard().items()},
          'pending_withdrawals':a.StudentWithdrawalM01.objects.filter(state__in=('requested','approved')).count(),'paid_withdrawals':a.StudentWithdrawalM01.objects.filter(state='paid').count()}
    return data,('M14 recorded obligations, not payable cash or settlement authorization.',),'recorded'


def sponsorship(req,now):
    contracts=a.SponsorshipAgreementM05.objects.filter(state="active",starts_at__lte=now,ends_at__gt=now,movement__isnull=False)
    return {'active_bank_linked_contract_kobo':contracts.aggregate(n=Sum(F("seat_count")*F("unit_kobo"),output_field=BigIntegerField())) ["n"] or 0,'active_bank_linked_agreements':contracts.count(),'sponsors':a.SponsorM05.objects.count(),'agreements':a.SponsorshipAgreementM05.objects.count(),'seat_records':a.SponsoredSeatM05.objects.count(),'accounts_with_sponsored_expiry':a.StudentUser.objects.filter(is_active=True,is_staff=False,sponsored_until__gt=now).count()},('Recorded agreements/seats and access expiry. Bank-linked contract face value is not recognized revenue, cash or independent funding verification.',),'recorded'


def conversion_fields(raw):
    return numeric_fields(raw,('window_days','scanned','verified_intro','house_linked','preview_linked','unlinked','unverifiable','truncated','preview_delivered','available','mature_verified_intro','observed_follow_on','grace_days'))


def growth(req,now):
    from .conversion_analytics_r174 import associations,retention
    q=a.StudentUser.objects.filter(is_staff=False,is_superuser=False,date_joined__gte=now-timedelta(days=req.days),date_joined__lte=now)
    x=associations(now,read_only=True);r=retention(now,read_only=True)
    return {'window_days':req.days,'registrations':q.count(),'currently_verified':q.filter(email_verified=True).count(),'association':conversion_fields(x),'retention':conversion_fields(r)},('R174 fixed 30-day attribution and 90-day retention windows; last touch association, not causal conversion. Truncation and unverifiable evidence remain explicit.',),'partial' if x.get('truncated') or x.get('unverifiable') or not r.get('available') or r.get('unverifiable') else 'recorded'


def career(req,now):
    from campus_gigs.models import JobOpportunity,JobSource,MaintenanceRun
    from cwic.models import OpportunitySource,Opportunity,OperationRun,CareerPublisherDirectory056
    from cwic.career_visibility056 import visible
    from campus_gigs.policy import publication_catalogue
    jobs=publication_catalogue(now)
    data={'active_unexpired_job_records':jobs.count(),'nigeria_confirmed_job_records':jobs.filter(nigeria_eligibility_status='confirmed').count(),'paid_confirmed_job_records':jobs.filter(paid_confirmed=True).count(),'published_opportunity_records':Opportunity.objects.filter(published=True).count(),'currently_visible_opportunities':visible(now).count(),'job_source_records':JobSource.objects.count(),'approved_opportunity_sources':OpportunitySource.objects.filter(approved=True,owner_blocked=False).count(),'publisher_records':CareerPublisherDirectory056.objects.count()}
    # Only explicitly known numeric measurement fields; never arbitrary details or URLs.
    runs=[]
    for row in MaintenanceRun.objects.order_by('-pk')[:20]:
        details=row.details if isinstance(row.details,dict) else {}
        measure=numeric_fields(details,('thread_cpu_ms','elapsed_ms','new_qualified','new_primary','published','held','rejected','duplicates','seen','accepted','checked','sources_checked','new_jobs','updated_jobs','duration_ms'))
        if measure:runs.append({**measure,'finished_at':row.finished_at.isoformat() if row.finished_at else None})
    data['recent_recorded_measurements']=runs
    return data,('Recorded eligibility/coverage, not a live job availability guarantee. Optional measurement fields absent when not recorded.',),'recorded'


def workers(req,now):
    from cwic.autopilot052 import tasks
    from cwic.operations_intelligence056 import task_health
    from cwic.models import OperationRun
    bounded(OperationRun.objects.all(),200)
    registered=tasks(); health=task_health(now)
    permitted=set(registered)
    data=[]
    for r in health[:200]:
        if r['task'] not in permitted:continue
        data.append({'task':r['task'],'interval_seconds':registered[r['task']][0],'state':status(r['state'],{'running','paused','overdue','not yet recorded','review required','disabled','scheduled','abandoned lease','retry due','retry waiting','not yet successful'}),'failures':r['failures'],'last_success':r['last_success'],'next_due':r['next_due'],'lease_until':r['lease_until']})
    return {'registered_tasks':len(registered),'observed_tasks':data,'dependencies':{'finance_exception_monitor':'Existing journal, bank matching and M14 evidence','opportunity_discovery':'Approved sources and optional cost admission','worker_claim_supervision_m08':'Existing worker leases/fences','autonomous_worker_supervision_m17':'Host supervision and durable receipts','push_delivery':'Configured notification delivery and consent','recovery_verification':'Existing recovery evidence; no automatic replay'}},('Configured intervals and last recorded scheduler evidence; no task executed by this report. No raw errors or host identifiers.',),'recorded'


def academic(req,now):
    from cwic import models as m
    notices=m.Announcement.objects.filter(withdrawn=False,expires_at__gt=now,unit__isnull=False,faculty='',course__isnull=True).exclude(level='')
    return {'institutions':m.University.objects.count(),'academic_units':m.AcademicUnit.objects.count(),'course_registry':m.AcademicCourse.objects.count(),'verified_memberships':m.AcademicMembership.objects.filter(verified=True).count(),'legacy_class_grant_flags':m.RepresentativeGrant.objects.filter(active=True,expires_at__gt=now).exclude(level='').count(),'current_class_notices':notices.count(),'active_circles':m.Circle.objects.filter(active=True).count(),'circle_memberships':m.CircleMembership.objects.count(),'worklife_catalogue':m.WorkLifeTool.objects.filter(active=True).count(),'recorded_academic_usage_30d':a.AcademicUsageM24.objects.filter(created_at__gte=now-timedelta(days=30),created_at__lte=now).aggregate(n=Sum('amount'))['n'] or 0,'recorded_circle_completions_30d':m.CircleCompletion.objects.filter(recorded_at__gte=now-timedelta(days=30),recorded_at__lte=now).count()},('Legacy class grant flags are not publishing authority; review exact class authorizations in Owner Control. Registry and server-recorded counts only. No private academic record contents, individual students or unmeasured local learning progress.',),'recorded'


def competitions(req,now):
    from cwic.models import DomainEvent
    from .campaigns_r64 import rows
    from .league_r105 import KIND, PUBLIC, ROUND
    from .campaigns_r64 import PREFIX
    league_kinds=[PREFIX+k for k in (KIND,PUBLIC,ROUND)]
    current=rows('campaign',limit=MAX_CAMPAIGNS+1)
    result={'sampled_current_campaigns':len(current[:MAX_CAMPAIGNS]),'challenge_campaigns_in_sample':sum(r.payload.get('terms',{}).get('kind')=='challenge' for r in current[:MAX_CAMPAIGNS]),'truncated':len(current)>MAX_CAMPAIGNS,'league_event_records':DomainEvent.objects.filter(kind__in=league_kinds).count()}
    return result,('Bounded latest campaign sample; league events are records, not participant or winner counts. No individual competition data.',),'partial' if result['truncated'] else 'recorded'


def commercial(req,now):
    from . import campaigns_r64 as c
    from .campaign_finance_r65 import summary
    from .campaign_accounting_m27a import verified_claim_projection,agreement_projection
    from .commercial_metrics_m27c import campaign_metrics,internal_metrics
    from .commercial_availability_m27c import current,paid_allowed
    from .placement_policy_m27b import current as placement_current
    from .placement_rules_m27b import HOSTS,compatible
    from .listing_rules_r163 import aware
    from .business_acquisition_rules_m26a import remaining_university_renewals, UNIVERSITY_AD_POLICY_V3
    from cwic.models import DomainEvent
    from .campaign_rules_r64 import CATEGORIES
    if req.campaign:
        row=c.latest('campaign',req.campaign)
        if row is None:raise Denied('Campaign not found')
        records=[row]
    else:records=c.rows('campaign',limit=MAX_CAMPAIGNS+1)
    partners=c.rows('partner',limit=MAX_CAMPAIGNS+1)
    revision,switches=current();placement_revision,placement=placement_current()
    out=[]
    for row in records[:MAX_CAMPAIGNS]:
        p=row.payload; cid=p['identity']; terms=p.get('terms',{})
        # Campaign identifier is an opaque, non-personal public campaign ID, not partner ID.
        if not isinstance(cid,str) or len(cid)!=32 or any(ch not in '0123456789abcdef' for ch in cid):continue
        end=aware(p['ends_at']);start=aware(p['starts_at']);targets=p.get('university_ids') or ([p['university']] if p.get('university') else [])
        d={'campaign':cid,'revision':row.pk,'state':status(p.get('state'),{'draft','submitted','approved','rejected','suspended','closed','cancelled','revoked'}),'category':status(terms.get('kind'),set(CATEGORIES)),'starts_at':start.isoformat(),'ends_at':end.isoformat(),'expired':end<=now,'target_count':len(targets),'target_basis':'Self-declared preference, not verified attendance','compatible_hosts':[h for h in sorted(HOSTS) if compatible(p,h,placement)]}
        try:
            direct=summary(cid);funded,collected,returned=c.funding(p)
            d.update(funded=funded,collected_kobo=collected,returned_kobo=returned,delivery_ready=bool(funded and paid_allowed(p) and c.delivery_ready(p,now)))
            projection=(verified_claim_projection(cid,state=direct) if direct else agreement_projection(cid,p['agreement']) if p.get('agreement') else None) if terms.get('kind') in ('campus_business','event') else None
            if direct and terms.get('kind') not in ('campus_business','event'):
                d['direct_recorded_kobo']=numeric_fields(direct,('total_kobo','collected','returned','recognized','deferred','net_revenue','net_contribution','prize_kobo','awarded_kobo'))
            d['accounting']=numeric_fields(projection,('gross_settled_kobo','refund_kobo','recognized_revenue_kobo','deferred_kobo','fees_kobo','net_tax_kobo','net_direct_cost_kobo','commission_gross_kobo','commission_net_kobo','commission_reversed_kobo','commission_receivable_kobo','commission_paid_kobo','commission_reserved_kobo','commission_recorded','commission_review_required','net_retained_kobo','pending_contract_kobo','period_review_required')) if projection is not None else None
        except (ValueError,KeyError,TypeError,ObjectDoesNotExist):d['accounting']=None;d['funded']=None;d['delivery_ready']=None;d['finance_conflict']=True
        metrics=campaign_metrics(cid);d['metrics']=numeric_fields(metrics,('served_count','viewed_count','click_count','reach_measured','reach_complete'))
        d['placements']=[{'host':r['placement'],'served':r['served']} for r in metrics['placement_counts'] if r['placement'] in HOSTS]
        d['institutions']=[numeric_fields(r,('institution','served','reach')) for r in metrics['institution_counts'] if type(r.get('institution')) is int and type(r.get('reach')) is int and r['reach']>=5][:250]
        claim=a.BusinessCampaignCommissionClaimM26A.objects.filter(campaign_identity=cid).first()
        if claim:
            d['commission_claim']=numeric_fields({'ordinal':claim.ordinal,'commission_kobo':claim.commission_kobo},('ordinal','commission_kobo'))
            d['commission_claim']['product']=status(claim.product_type,{'listing','university_ad'})
            d['commission_claim']['policy_basis']='historical_calendar_window' if claim.window_end else 'count_based'
            d['commission_claim']['basis']='Recorded immutable claim, not payout authorization'
            if claim.product_type=='university_ad' and not claim.window_end:
                latest=a.BusinessCampaignCommissionClaimM26A.objects.filter(acquisition_id=claim.acquisition_id,product_type='university_ad').order_by('-ordinal').first()
                d['commission_claim']['remaining_consecutive_renewals']=remaining_university_renewals(latest.ordinal)
            elif claim.window_end:d['commission_claim']['historical_window_end']=claim.window_end.isoformat()
        out.append(d)
    house=internal_metrics(read_only=True);result={'switch_revision':revision,'switches':switches,'placement_revision':placement_revision,'placement_policy':placement,'campaigns':out,'truncated':len(records)>MAX_CAMPAIGNS,'partner_sample_count':len(partners[:MAX_CAMPAIGNS]),'approved_partner_sample_count':sum(r.payload.get('state')=='approved' for r in partners[:MAX_CAMPAIGNS]),'partner_sample_truncated':len(partners)>MAX_CAMPAIGNS,'internal_plus':numeric_fields(house,('served','viewed','clicked')),'internal_conversion_association':conversion_fields(house['conversion_association']),'internal_retention':conversion_fields(house['retention'])}
    return result,('Served is not viewed; measured reach may be incomplete and small institution cohorts suppressed. Internal promotion is not commercial revenue or billable impression. Settlement associations are not causal conversions. Campaign readiness is not per-user delivery permission.',),'partial' if result['truncated'] or result['partner_sample_truncated'] or house['conversion_association'].get('truncated') or house['conversion_association'].get('unverifiable') or not house['retention'].get('available') or house['retention'].get('unverifiable') or any(x.get('finance_conflict') or not x['metrics'].get('reach_complete') for x in out) else 'recorded'


def resources(req,now):
    from .supervision_r179 import resources as read_resources
    result=read_resources(now)
    return result,('Owner-attested reconciled budget and recorded local resource counters. No actual provider cost, visual inference capacity or spare capacity assumed. Generation remains disabled; no inference requested.',),'partial'


def support(req,now):
    from cwic.models import DomainEvent,EventDelivery056,PushEndpoint
    from .supervision_r179 import support_metrics
    data=support_metrics(now,req.days);start=now-timedelta(days=req.days)
    data.update(notification_event_records=DomainEvent.objects.filter(kind__in=('connect.announcement.published','circle.session.scheduled','opportunity.deadline.approaching'),created_at__gte=start,created_at__lte=now).count(),consumer_delivery_records=EventDelivery056.objects.count(),active_push_endpoints=PushEndpoint.objects.filter(active=True).count(),endpoints_with_recorded_send=PushEndpoint.objects.filter(last_sent_at__gte=start,last_sent_at__lte=now).count())
    return data,('Bounded observed legacy tickets only; small category cohorts suppressed. Escalation, response time and automated resolution unavailable until lifecycle integration. No transcripts or account IDs.',),'partial'


def security(req,now):
    from cwic.models import SecurityIncident,TaskRecovery056,TrustedDevice,DeviceRecovery
    from cwic.operations_intelligence056 import governance_health,event_health
    q=SecurityIncident.objects.filter(last_seen__gte=now-timedelta(days=req.days),last_seen__lte=now)
    g=governance_health(now); e=event_health(now)
    return {'window_days':req.days,'incident_records':q.count(),'open_incidents':q.filter(status='open').count(),'incident_signals':q.aggregate(n=Sum('signal_count'))['n'] or 0,'recovery_episodes':TaskRecovery056.objects.count(),'recovery_verified':TaskRecovery056.objects.filter(verified_at__isnull=False).count(),'device_recovery_records':DeviceRecovery.objects.count(),'unrevoked_devices':TrustedDevice.objects.filter(revoked_at__isnull=True).count(),'governance':numeric_fields(g,('pending','older_7_days','older_30_days','withdrawn_requests','pending_deletion','pending_safeguarding','open_reports')),'events':{k:v for k,v in e.items() if type(v) is int and k in ('not_enrolled','pending','processing','failed','dead','completed','due','retry_due','stale_processing','overdue')}},('Aggregate observed security signals, not confirmed compromise. No account IDs, secrets or incident content.',),'recorded'


def release(req,now):
    from cwic.release_gate056 import observed_status,GATES
    obs=observed_status(now)
    return {'source_revision':'R179','source_unit':'M27F','source_units_closed_at_parent':29,'source_units_total':42,'observed_gate_state':status(obs.get('state'),{'unobserved','blocked_or_unavailable','attested_evidence_passed'}),'required_gate_count':len(GATES),'observed_blocker_count':len(obs.get('blockers',[])),'native_acceptance':'pending in source handoff','installation_authorized_by_report':False,'production_authorized_by_report':False},('Source revision is not a live deployment attestation. Release authorization remains exclusively in existing release gate.',),'recorded'


def simulation(req,now):
    from .business_rules_m09 import forecast
    row,p,_=current_policy(now)
    # Explicit gross scenario (100% net, zero hypothetical tax/cost), not a forecast claim.
    result=forecast(p,req.subscribers,req.months,10000,0,0)
    return {'subscribers':req.subscribers,'months':req.months,'assumed_net_bps':10000,'assumed_cost_kobo':0,'assumed_tax_bps':0,'projection':{k:v for k,v in result.items() if type(v) in (int,bool)}},('Illustration assumes every subscriber pays every period; zero tax/cost is a scenario assumption, not a measurement or recommendation. No mutations or payout.',),'scenario'


READERS={k:v for k,v in [('knowledge',knowledge),('finance',finance),('subscriptions',subscriptions),('ambassadors',ambassadors),('sponsorship',sponsorship),('growth',growth),('career',career),('workers',workers),('academic',academic),('competitions',competitions),('commercial',commercial),('resources',resources),('support',support),('security',security),('release',release),('simulation',simulation)]}


class ReadBudget:
    """Bound cumulative database work; no per-request model budget is consumed."""
    def __init__(self, seconds=15, queries=600):
        self.deadline=monotonic()+seconds
        self.remaining=queries

    def __call__(self, execute, sql, params, many, context):
        self.remaining-=1
        if self.remaining<0 or monotonic()>self.deadline:
            raise Denied('Investigation query/time bound reached')
        # Fixed safety statements are issued before entering this wrapper.
        # Do not permit a future adapter to accidentally write or lock rows.
        if many or not sql.lstrip().upper().startswith(('SELECT','SAVEPOINT ','RELEASE SAVEPOINT ','ROLLBACK TO SAVEPOINT ')) or 'FOR UPDATE' in sql.upper():
            raise Denied('Non-read operation refused')
        return execute(sql,params,many,context)


def investigate(actor,raw,*,mfa_check=None):
    if not owner_allowed(actor):raise PermissionError('Owner only')
    req=parse(raw)
    now=timezone.now()
    if settings.CW_OWNER_MFA_REQUIRED and (mfa_check is None or not mfa_check()):raise PermissionError('Fresh owner MFA required')
    # Fixed transaction safety statements, never user-provided SQL. SQLite development
    # uses the same explicitly read-only adapters; production PostgreSQL enforces read-only.
    try:
        nested=connection.in_atomic_block
        with transaction.atomic():
            if connection.vendor=='postgresql':
                if nested:raise Denied('Independent read-only investigation transaction required')
                with connection.cursor() as cursor:
                    cursor.execute('SET TRANSACTION READ ONLY')
                    cursor.execute("SET LOCAL statement_timeout = '5000ms'")
            budget=ReadBudget()
            with connection.execute_wrapper(budget):
                fresh_actor=a.StudentUser.objects.filter(pk=actor.pk).first()
                if not owner_allowed(fresh_actor):raise PermissionError('Owner permission changed')
                if not settings.CWIC_CANDIDATE_ENABLED:raise Denied('Owner intelligence runtime is disabled')
                data,limits,state=READERS[req.tool](req,now)
                if not owner_allowed(a.StudentUser.objects.filter(pk=actor.pk).first()) or (settings.CW_OWNER_MFA_REQUIRED and not mfa_check()):raise PermissionError('Owner permission changed')
                if monotonic()>budget.deadline:raise Denied('Investigation time bound reached')
                return envelope(req,timezone.now(),data,state=state,limitations=limits,observed=now)
    except (Denied,DatabaseError,ObjectDoesNotExist,ValueError,KeyError,TypeError,OverflowError,OSError):
        return envelope(req,now,{},state='unavailable',limitations=('Authoritative evidence unavailable, inconsistent or outside the bounded report. Use the existing owner board for reviewed investigation.',))
