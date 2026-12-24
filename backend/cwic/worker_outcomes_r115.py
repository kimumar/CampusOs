"""Named scheduler outcome contracts. Unknown shapes fail closed as partial.
Counts are evidence of completed work only for the named handler, not a
universal success signal. Nested failures take precedence over progress.
"""
from collections.abc import Mapping

# Counters that prove useful work, with separate adverse signals below.
PROGRESS = {
    'maintenance': ('expired_publishing_grants','expired_grants','expired_opportunities','closed_sessions','expired_auth_throttle_buckets_removed','expired_device_recovery_removed','challenges_removed','invites_removed','stale_push_tokens_removed','request_nonces_removed','expired_browser_handoffs_removed'),
    'finance': ('receipts','commissions','payouts','recognitions'),
    'opportunity_discovery': ('processed',), 'operational_event_aggregation': ('done',),
    'worker_claim_supervision_m08': ('observations',),
    'recovery_verification': ('corrupt_cache_removed','task_recoveries_verified','replays_verified'),
    'institutional_notice_discovery': ('processed',), 'opportunity_verification': ('checked',),
    'opportunity_source_qualification': ('checked',), 'career_broad_search_discovery': ('requests','promoted','official_targets_seeded'),
    'career_publisher_directory_discovery': ('checked',), 'knowledge_refresh': ('successful',),
    'public_source_cache_prune': ('expired_public_cache_rows',), 'bank_statement_match': ('matched',),
    'student_retention_in_app_review': ('reviewed',), 'student_retention_push_m08': ('sent',),
    'student_referral_recovery_review': ('processed',), 'ambassador_eligibility_supervision_m12': ('checked',),
    'paystack_exact_item_fee_discovery_m13': ('verified',), 'reward_withdrawal_invariant_audit_m14': ('entries_checked','withdrawals_checked'),
    'promotion_refund_reconciliation_m15': ('checked',), 'promotion_failed_checkout_release_m15': ('checked',),
    'reward_evidence_accrual_m14': ('processed',), 'reward_refund_reconciliation_m14': ('checked',),
    'scheduled_feature_changes_m11': ('processed',), 'opportunity_deadline_signals': ('shared_deadline_events',),
    'push_delivery': ('events','sent','coalesced'), 'provider_receipt_audit': ('checked',),
    'provider_case_review': ('verified',), 'provider_settlement_proposals': ('examined',),
    'trust_apple_risk': ('checked',), 'trust_incident_scan': ('events',),
    'trust_incident_remediation': ('sessions_repaired','incidents_escalated','expired_sessions_retired','inactive_push_endpoints'),
    'worklife_link_health': ('checked',), 'google_earned_revenue_reconciliation': ('recognized',),
    'google_refund_principal_m14': ('checked',), 'google_itemised_earned_r46': ('recognized_kobo',),
    'google_itemised_rewards_r47': ('captured',), 'google_earnings_ingestion_r47': ('staged',),
    'subscription_renewal_reminders': ('sent',), 'worklife': ('processed',), 'opportunities': ('sources',),
}
ADVERSE={'failed','failures','failed_sources','source_errors','errors','error','invalid','exceptions','dead','stale','retry','review','review_required','risk_review','unavailable','unmatched','unbound','not_available','historical_review','ambiguous','entry_issues','withdrawal_issues','projection_review','actual_review','malformed_candidates','unknown','error_class','pending','missing_service_intervals','missing_verified_dates','missing_payout_dates'}
BAD_STATES={'partial','failed','error','interrupted','review','review_required','unavailable','retry','dead','stale','superseded','historical_review','unmatched','unbound','not_available','pending_review','provider_unavailable'}
DEFERRED={'deferred','rate_limited','provider_backoff','disabled_pending_api_review','budget_denied'}
COUNTERS={'paystack_live_renewal_reconciliation','paystack_agreement_reconciliation','google_live_purchase_reconciliation','google_known_order_reconciliation','google_missing_known_reconciliation','google_historical_inventory_m13','google_recent_void_reconciliation','google_live_notification_reconciliation','google_sandbox_notification_reconciliation','google_unmatched_notification_reconciliation'}
# Only known terminal outcomes qualify; other status counters remain partial.
TERMINAL={'verified','done','processed','active','cancelled','canceled','expired','revoked','refunded','recognized','historical_bound','ignored','duplicate','completed','confirmed','paid','disabled','non_renewing','not_renewing','handled','settled','sandbox_verified','posted','promoted'}

def positive(value):
    return value is True or (type(value) is int and value>0) or (isinstance(value,(list,dict)) and bool(value))

def adverse(value,depth=0):
    if depth>12:return True
    if isinstance(value,Mapping):
        for key,item in value.items():
            if key in ADVERSE and (positive(item) or isinstance(item,str) and bool(item.strip())):return True
            if key in ('status','state','outcome') and isinstance(item,str) and item in BAD_STATES:return True
            if key in ('passed','matches','complete','success') and item is False:return True
            if key in ('busy','stale') and item is True:return True
            if adverse(item,depth+1):return True
    elif isinstance(value,list):return any(adverse(item,depth+1) for item in value)
    return False

def counter_outcome(data):
    if any(type(v) is not int or v<0 for v in data.values()):return 'partial'
    if any(v and k not in TERMINAL for k,v in data.items()):return 'partial'
    return 'success' if any(data.values()) else 'idle'

def named_outcome(name,data):
    if not isinstance(data,dict):return 'partial'
    if adverse(data):return 'partial'
    if data.get('deferred_budget') is True or positive(data.get('deferred')) or (isinstance(data.get('status'),str) and data['status'] in DEFERRED) or data.get('search')=='provider_backoff':return 'deferred'
    if data.get('enabled') is False or data.get('configured') is False or data.get('disabled') is True or data.get('status')=='providers_not_configured':return 'idle'
    if name in COUNTERS:
        if 'money_moved' in data and data['money_moved'] is not False:return 'partial'
        return counter_outcome({k:v for k,v in data.items() if k not in ('complete','money_moved')})
    if name=='provider_checkout_reconciliation':
        outcomes=data.get('outcomes')
        if not isinstance(outcomes,dict) or any(type(v) is not int or v<0 for v in outcomes.values()) or data.get('checked')!=sum(outcomes.values()):return 'partial'
        return counter_outcome(outcomes)
    if name=='provider_manual_catalogue_readback_m10':
        return 'success' if data and set(data)<= {'google','paystack'} and all(isinstance(v,dict) and v.get('matches') is True for v in data.values()) else 'partial'
    if name=='business_policy_consumer_sync_m09':
        if set(data)!= {'activation','sync','verification'} or not all(isinstance(v,dict) for v in data.values()):return 'partial'
        a,s,v=(data[k] for k in ('activation','sync','verification'))
        if a.get('state') not in ('none','pending','applied') or type(s.get('checked')) is not int or not {'projection_review','actual_review'}<=set(v):return 'partial'
        return 'success' if a['state']=='applied' or s.get('synced',0)>0 else 'idle'
    if name=='reward_capture_evidence_m13':
        if not all(isinstance(data.get(k),dict) for k in ('discovery','retry')):return 'partial'
        if positive(data['retry'].get('deferred')):return 'deferred'
        return 'success' if positive(data['discovery'].get('checked')) or positive(data['retry'].get('checked')) else 'idle'
    if name=='opportunity_eu_funding_discovery':return 'success' if data.get('status')=='success' else 'partial'
    if name=='briefing':return 'success' if {'overview','operational','executive','task_health','governance','event_health','diagnostics'}<=set(data) else 'partial'
    if name=='finance_exception_monitor':return 'success' if 'unallocated_bank_receipts_count' in data and 'bank_lines_with_conflicting_match_routes' in data else 'partial'
    if name=='infrastructure_evidence_review_r115':return 'success' if data.get('reviewed')==1 and type(data.get('reminders')) is int and isinstance(data.get('providers'),list) else 'partial'
    if name=='paystack_provider_history_discovery_m13':
        if not isinstance(data.get('results'),list) or data.get('renewals_scanned')!=len(data['results']):return 'partial'
        # This result can contain per-record provider statuses; do not infer successful reconciliation from scanning alone.
        return 'success' if data['results'] and all(isinstance(v,dict) and type(v.get('pages')) is int and v['pages']>0 for v in data['results']) else ('partial' if data['results'] else 'idle')
    if name=='ambassador_weekly_performance_r12':
        weeks=data.get('weeks')
        if not isinstance(weeks,list) or not all(isinstance(v,dict) and type(v.get('snapshot')) is int and type(v.get('created')) is bool for v in weeks):return 'partial'
        return 'success' if weeks else 'idle'
    if name=='autonomous_worker_supervision_m17':
        # Supervision emits observations, not a guarantee that every worker is healthy.
        return 'success' if type(data.get('workers_observed')) is int and data['workers_observed']>=0 else 'partial'
    keys=PROGRESS.get(name)
    if keys:
        counts=[data[k] for k in keys if k in data]
        if not counts or any(type(v) is not int or v<0 for v in counts):return 'partial'
        return 'success' if any(counts) else 'idle'
    return 'partial'

SPECIAL = {'briefing','finance_exception_monitor','business_policy_consumer_sync_m09','reward_capture_evidence_m13','opportunity_eu_funding_discovery','provider_checkout_reconciliation','provider_manual_catalogue_readback_m10','infrastructure_evidence_review_r115','paystack_provider_history_discovery_m13','ambassador_weekly_performance_r12','autonomous_worker_supervision_m17'}
REGISTERED = frozenset(PROGRESS) | COUNTERS | SPECIAL
