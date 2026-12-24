"""Bounded recurring tasks with durable claims and recovery. No spending or code changes."""
import secrets,os,io,json
from datetime import timedelta
from django.db.models import Q
from django.utils import timezone
from django.core.management import call_command
from .models import OperationRun,TrustChallenge,PublishingGrant,CircleInvitation,RequestReplay,PushEndpoint
from .operations import maintenance,overview
from .operations_rules056 import retry_seconds
from .finance051 import reconcile
from .discovery_service053 import discover_adaptive

def bounded_delete(query, limit=1000):
    ids=list(query.order_by("pk").values_list("pk",flat=True)[:limit])
    return query.filter(pk__in=ids).delete()[0]

def maintain():
    result=maintenance();now=timezone.now()
    from accounts.throttle_store_r95 import prune as prune_auth_throttles
    result['expired_auth_throttle_buckets_removed']=prune_auth_throttles()
    result['publishing_grants']=result['expired_publishing_grants']
    # Only expired ephemeral cryptographic challenges/invites. No academic/financial deletion.
    from .models import DeviceRecovery
    result['expired_device_recovery_removed']=bounded_delete(DeviceRecovery.objects.filter(expires_at__lt=now-timedelta(days=1)))
    result['challenges_removed']=bounded_delete(TrustChallenge.objects.filter(expires_at__lt=now-timedelta(days=1)))
    result['invites_removed']=bounded_delete(CircleInvitation.objects.filter(expires_at__lt=now-timedelta(days=7)))
    result['stale_push_tokens_removed']=bounded_delete(PushEndpoint.objects.filter(Q(session__revoked_at__lt=now-timedelta(days=1))|Q(session__expires_at__lt=now-timedelta(days=1))))
    result['request_nonces_removed']=bounded_delete(RequestReplay.objects.filter(expires_at__lt=now))
    from .models import BrowserIdentityFlow
    expired=list(BrowserIdentityFlow.objects.filter(expires_at__lte=now).order_by('expires_at').values_list('pk',flat=True)[:1000])
    result['expired_browser_handoffs_removed']=BrowserIdentityFlow.objects.filter(pk__in=expired,expires_at__lte=now).delete()[0]
    return result

def command(name):
    buf=io.StringIO();call_command(name,apply=True,stdout=buf)
    raw=buf.getvalue().strip()
    if name=='cwic_opportunity_import':
        result=json.loads(raw.splitlines()[-1]);return result
    import re
    match=re.fullmatch(r'(\d+) validated catalogue entries; applied=True',raw.splitlines()[-1]) if raw else None
    return {'processed':int(match.group(1))} if match else {'status':'partial'}

def briefing():
    from .owner_metrics055c import owner_metrics
    from .operations055n import executive
    from .operations_intelligence056 import task_health,governance_health,event_health
    from .diagnostics056 import diagnostic_snapshot
    from accounts.supervision_r179 import build_briefing
    from django.db import DatabaseError
    try:supervision=build_briefing()
    except (DatabaseError,ValueError,RuntimeError,KeyError,TypeError,OSError):supervision={'state':'unavailable'}
    return {'supervision_r179':supervision,'overview':overview(),'operational':owner_metrics(),'executive':executive(),
            'task_health':task_health(),'governance':governance_health(),'event_health':event_health(),'diagnostics':diagnostic_snapshot()}

def tasks():
    from django.conf import settings
    items={'maintenance':(900,maintain),'finance':(3600,lambda:reconcile(limit=500)),'briefing':(86400,briefing),'opportunity_discovery':(900,discover_adaptive)}
    from .operations_intelligence056 import consume
    items['operational_event_aggregation']=(60,consume)
    from .supervision_m08 import observe
    items['worker_claim_supervision_m08']=(300,observe)
    from .autonomous_supervision_m17 import supervise as supervise_autonomous_workers
    items['autonomous_worker_supervision_m17']=(300,supervise_autonomous_workers)
    from .recovery056 import sweep
    items['recovery_verification']=(300,sweep)
    from .finance_health056 import diagnostics
    def finance_exception_monitor():
        from accounts.supervision_r179 import exceptional
        data=diagnostics()
        from django.db import DatabaseError
        try:supervision=exceptional(finance_data=data)
        except (DatabaseError,ValueError,RuntimeError,KeyError,TypeError,OSError):supervision={'state':'unavailable'}
        return {**data,'supervision_r179':supervision}
    items['finance_exception_monitor']=(3600,finance_exception_monitor)
    if os.environ.get('CW_SUBSCRIPTION_REMINDERS_SEND','0')=='1':
        def renewal_reminders():
            buf=io.StringIO()
            call_command('send_subscription_reminders',send=True,limit=100,stdout=buf,stderr=io.StringIO())
            import re
            match=re.fullmatch(r'Attempted: (\d+); sent: (\d+); failed: (\d+)',buf.getvalue().strip())
            if not match:return {'status':'partial'}
            attempted,sent,failed=map(int,match.groups())
            return {'attempted':attempted,'sent':sent,'failed':failed}
        items['subscription_renewal_reminders']=(3600,renewal_reminders)
    # Class-only communication: retire broad institution notice discovery scheduling.
    from .opportunity_service054 import verify_adaptive
    from .finance054 import match_statement
    items['opportunity_verification']=(300,verify_adaptive)
    from .autonomous_opportunities056 import qualify
    def qualify_opportunity_sources():
        from .career_visibility056 import visible
        from campus_gigs.career_scale_r80 import bounded_passes
        from accounts.worker_run056y import checkpoint
        critical=visible().count()<1000
        return bounded_passes(lambda:qualify(limit=10 if critical else 5),critical=critical,max_passes=3,seconds=100,progress_key='checked',checkpoint=checkpoint)
    items['opportunity_source_qualification']=(900,qualify_opportunity_sources)
    from .career_search_m04 import discover as discover_career_sources
    items['career_broad_search_discovery']=(3600,discover_career_sources)
    from .eu_funding_discovery_m04 import discover as discover_eu_funding
    items['opportunity_eu_funding_discovery']=(21600,discover_eu_funding)
    if os.environ.get('CW_CAREER_TRUSTED_DIRECTORIES'):
        from .publisher_directory056 import refresh
        items['career_publisher_directory_discovery']=(900,refresh)
    if os.environ.get('CW_KNOWLEDGE_FEEDS'):
        from .knowledge056 import refresh as refresh_knowledge
        items['knowledge_refresh']=(3600,refresh_knowledge)
    from accounts.infra_evidence_review_r115 import scheduled_review as review_infra_evidence
    items['infrastructure_evidence_review_r115']=(1800,review_infra_evidence)
    from .source_cache056 import prune
    items['public_source_cache_prune']=(86400,prune)
    items['bank_statement_match']=(3600,match_statement)
    from accounts.policy_runtime_m09 import sync_pending as sync_business_policy,audit_effective as audit_business_policy
    from accounts.scheduled_policy_m09_r31 import apply_due as apply_due_business_policy
    def sync_business():
        return {'activation':apply_due_business_policy(),'sync':sync_business_policy(limit=100),'verification':audit_business_policy()}
    items['business_policy_consumer_sync_m09']=(60,sync_business)
    from accounts.growth_server_m03 import review_retention
    items['student_retention_in_app_review']=(3600,lambda:review_retention(limit=100))
    from accounts.retention_push_m08 import enabled as retention_push_enabled,deliver as retention_push
    if retention_push_enabled():items['student_retention_push_m08']=(21600,retention_push)
    from accounts.withdrawals_m01 import reconcile_recovery
    items['student_referral_recovery_review']=(3600,lambda:reconcile_recovery(limit=50))
    from accounts.ambassador_roster_m12 import supervise as ambassador_supervise
    items['ambassador_eligibility_supervision_m12']=(300,ambassador_supervise)
    from accounts.performance_m12_r12 import latest_closed_week
    items['ambassador_weekly_performance_r12']=(3600,latest_closed_week)

    if not settings.DEBUG and getattr(settings,'CW_M13_PROVIDER_HISTORY_DISCOVERY_ENABLED',False):
        from accounts.provider_history_discovery_m13 import scan_active as discover_provider_history
        items['paystack_provider_history_discovery_m13']=(900,lambda:discover_provider_history(limit=20,pages_per_run=2))
        from accounts.paystack_fee_evidence_r37 import scan_fees
        if getattr(settings,'PAYSTACK_SECRET_KEY','').startswith('sk_live_'):items['paystack_exact_item_fee_discovery_m13']=(900,lambda:scan_fees(limit=10))
    if not settings.DEBUG and getattr(settings,'CW_M14_FINANCIAL_CORE_ENABLED',False):
        from accounts.financial_core_m14 import audit_withdrawal_invariants
        items['reward_withdrawal_invariant_audit_m14']=(900,lambda:audit_withdrawal_invariants(limit=10000))
    if not settings.DEBUG and getattr(settings,'CW_M15_PROMOTIONS_ENABLED',False):
        from accounts.promotions_m15 import reconcile_refunds,release_retryable_reservations
        items['promotion_refund_reconciliation_m15']=(1800,lambda:reconcile_refunds(limit=100))
        items['promotion_failed_checkout_release_m15']=(900,lambda:release_retryable_reservations(limit=100))
    if (getattr(settings,'CW_M14_FINANCIAL_CORE_ENABLED',False) and not settings.DEBUG
            and all(getattr(settings,n,False) for n in ('CW_OWNER_MFA_REQUIRED','CW_TRUST_REQUIRED','CWIC_CANDIDATE_ENABLED'))):
        from accounts.settled_evidence_m13 import seed_missing_capture_attempts,retry_pending_captures
        from accounts.financial_core_m14 import process_pending_evidence,reconcile_refunded_entries
        def capture_evidence_batch():
            discovered=seed_missing_capture_attempts(limit=100)
            retried=retry_pending_captures(limit=50)
            return {'discovery':discovered,'retry':retried,'money_moved':False}
        items['reward_capture_evidence_m13']=(900,capture_evidence_batch)
        items['reward_evidence_accrual_m14']=(900,lambda:process_pending_evidence(limit=50))
        items['reward_refund_reconciliation_m14']=(1800,lambda:reconcile_refunded_entries(limit=100))
    from accounts.scheduled_features_m11 import apply_due
    items['scheduled_feature_changes_m11']=(60,apply_due)
    from .push054 import configured,deliver
    if configured():
        from .deadline_events055 import schedule_deadlines
        items['opportunity_deadline_signals']=(900,schedule_deadlines)
        items['push_delivery']=(30,deliver)
    paystack_readback=os.environ.get('CW_PAYSTACK_CHECKOUT_RECONCILE','0')=='1'
    opay_readback=os.environ.get('CW_OPAY_CHECKOUT_RECONCILE','0')=='1'
    if opay_readback:
        from accounts.checkout_batch_m51a import reconcile_checkouts
        items['provider_checkout_reconciliation']=(900,lambda:reconcile_checkouts(limit=20,paystack=paystack_readback,opay=True))
    elif paystack_readback:
        from accounts.checkout_reconcile_m01 import reconcile_pending
        items['provider_checkout_reconciliation']=(900,lambda:reconcile_pending(limit=20))
    from accounts.paystack_live_m01 import configured as live_renewal_configured, process as live_renewal_process
    if live_renewal_configured():
        items['paystack_live_renewal_reconciliation']=(300,lambda:live_renewal_process(limit=10))
        from accounts.provider_recovery_m01 import reconcile_agreements
        items['paystack_agreement_reconciliation']=(3600,lambda:reconcile_agreements(limit=10))
    from accounts.google_live_m01 import configured as live_google_configured,reconcile as live_google_reconcile
    if live_google_configured() or live_renewal_configured():
        from accounts.provider_prices_m10 import reconcile_manual_catalogues
        items['provider_manual_catalogue_readback_m10']=(900,reconcile_manual_catalogues)
    if live_google_configured():
        items['google_live_purchase_reconciliation']=(300,lambda:live_google_reconcile(limit=10))
        from accounts.google_history_m01 import reconcile_known,scan_voids,reconcile_missing_known
        items['google_known_order_reconciliation']=(3600,lambda:reconcile_known(limit=10))
        items['google_missing_known_reconciliation']=(3600,lambda:reconcile_missing_known(limit=10))
        from accounts.google_history_inventory_r37 import scan_inventory
        items['google_historical_inventory_m13']=(3600,lambda:scan_inventory(limit=10))
        items['google_recent_void_reconciliation']=(86400,lambda:scan_voids(max_pages=5))
        if getattr(settings,'CW_GOOGLE_SETTLEMENT_ENABLED',False):
            from accounts.google_settlement_m01 import recognize
            items['google_earned_revenue_reconciliation']=(3600,lambda:recognize(limit=30))
            if getattr(settings,'CW_M14_FINANCIAL_CORE_ENABLED',False) and all(getattr(settings,n,False) for n in ('CW_OWNER_MFA_REQUIRED','CW_TRUST_REQUIRED','CWIC_CANDIDATE_ENABLED')):
                from accounts.google_refund_accounting_r37 import reconcile_batch
                items['google_refund_principal_m14']=(1800,lambda:reconcile_batch(limit=10))
                from accounts.google_itemised_settlement_r46 import recognize as recognize_itemised
                items['google_itemised_earned_r46']=(3600,lambda:recognize_itemised(limit=30))
                from accounts.google_itemised_rewards_r47 import capture_batch
                items['google_itemised_rewards_r47']=(900,lambda:capture_batch(limit=30))
                from accounts.google_earnings_stage_r47 import configured as earnings_configured,fetch_months
                if earnings_configured():items['google_earnings_ingestion_r47']=(86400,fetch_months)
    from accounts.rtdn_queue_m01 import configured as google_queue_configured, process as google_queue_process
    if google_queue_configured():
        items['google_sandbox_notification_reconciliation' if settings.DEBUG else 'google_live_notification_reconciliation']=(300,lambda:google_queue_process(limit=10))
        from accounts.unmatched_google_m01 import reconcile as unmatched_google_reconcile
        items['google_unmatched_notification_reconciliation']=(300,lambda:unmatched_google_reconcile(limit=10))
    if os.environ.get('CW_PAYSTACK_READONLY_AUDIT','0')=='1':
        def provider_audit():
            from accounts.paystack_reconcile035 import audit
            row=audit(limit=50)
            if row.status!='success':raise RuntimeError('Provider audit incomplete')
            return {'checked':len(row.details.get('records',[])),'audit_run_id':row.pk}
        items['provider_receipt_audit']=(86400,provider_audit)
    if os.environ.get('CW_PAYSTACK_CASE_REVIEW','0')=='1':
        from .provider_cases055l import refresh as refresh_provider_cases
        items['provider_case_review']=(300,refresh_provider_cases)
    if os.environ.get('CW_PAYSTACK_SETTLEMENT_PROPOSALS','0')=='1':
        from .provider_settlement055k import proposals
        items['provider_settlement_proposals']=(86400,proposals)
    from .apple_risk055f import configured as apple_risk_enabled,refresh as apple_risk_refresh
    if apple_risk_enabled():items['trust_apple_risk']=(1800,apple_risk_refresh)
    if getattr(settings,'CW_TRUST_ENABLED',False):
        from .incident055g import scan
        items['trust_incident_scan']=(300,scan)
        from .incident_actions055h import remediate
        items['trust_incident_remediation']=(300,remediate)
    if os.environ.get('CW_WORKLIFE_LINK_HEALTH','0')=='1':
        from .worklife_health056 import scan
        items['worklife_link_health']=(900,scan)
    if os.environ.get('CW_WORKLIFE_CATALOGUE_URL'):items['worklife']=(86400,lambda:command('cwic_worklife_refresh'))
    if os.environ.get('CW_OPPORTUNITY_FEEDS'):items['opportunities']=(86400,lambda:command('cwic_opportunity_import'))
    return items

def tick(now=None):
    # Also protect direct service callers, not only the management command.
    from .worker_lock_m07 import cycle_lock
    from accounts.worker_run056y import checkpoint
    checkpoint()
    with cycle_lock() as held:
        if not held:return {'cycle':'skipped_existing_worker'}
        return _tick_claimed(now)


def _tick_claimed(now=None):
    result={}
    from .task_control_m07 import claim,track,TaskStop,paused,complete_claim,release_claim
    from .operations055n import priority,resource_summary,BACKGROUND
    from .worker_recovery_rules_r111 import ordered_tasks
    configured=tasks()
    due=dict(OperationRun.objects.filter(task__in=configured).values_list('task','next_due'))
    for name,(interval,handler) in ordered_tasks(configured,due,timezone.now(),priority):
        from accounts.worker_run056y import checkpoint, WorkerStop
        checkpoint()
        if name in BACKGROUND and resource_summary()['discovery_paused']:
            result[name]='deferred_resource_pressure';continue
        at=timezone.now();lease=secrets.token_hex(16)
        if paused(name):result[name]='paused';continue
        from .recovery056 import observe_task
        if name!='recovery_verification': observe_task(name,True)
        row=claim(name,at,lease)
        if row is None:
            if OperationRun.objects.filter(task=name,last_error='recovery_review_required').exists():result[name]='review_required'
            continue
        row.refresh_from_db(fields=['failures','lease_id','lease_until','lease_fencing_token','lease_host','lease_host_fencing_token'])
        try:
            with track(name,lease,row.lease_fencing_token) as returned:
                summary=handler()
                returned.update(interval=interval,summary=summary)
            finished=timezone.now()
            updated=complete_claim(row,lease,finished=finished,interval=interval,summary=summary)
            if updated:
                from .worker_recovery_rules_r111 import classify_receipt
                _,_,outcome=classify_receipt(summary,name)
                result[name]='ok' if outcome=='success' else outcome
            else:
                updated=release_claim(row,lease,next_due=timezone.now()+timedelta(seconds=interval))
                result[name]='review_required' if updated and OperationRun.objects.filter(pk=row.pk,last_error='recovery_review_required').exists() else ('interrupted' if updated else 'stale_claim')
        except TaskStop:
            updated=release_claim(row,lease,next_due=timezone.now()+timedelta(seconds=interval))
            result[name]='review_required' if updated and OperationRun.objects.filter(pk=row.pk,last_error='recovery_review_required').exists() else ('interrupted' if updated else 'stale_claim');continue
        except WorkerStop:
            release_claim(row,lease,next_due=timezone.now())
            raise
        except Exception as exc:
            # Never expose provider responses, secret URLs or personal information in owner summary.
            attempts=min(row.failures+1,30);delay=retry_seconds(attempts)
            updated=release_claim(row,lease,next_due=timezone.now()+timedelta(seconds=delay),failures=attempts,last_error=type(exc).__name__[:100],outcome='failed')
            result[name]='review_required' if updated and OperationRun.objects.filter(pk=row.pk,last_error='recovery_review_required').exists() else ('failed' if updated else 'stale_claim')
        if updated and name!='recovery_verification': observe_task(name,True)
    return result
