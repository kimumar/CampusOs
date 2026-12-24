"""Owner-only configuration, consent, and commercial lead planning endpoints."""
import json
import time
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import IntegrityError
from django.http import HttpResponseForbidden,HttpResponse
from django.shortcuts import render,redirect
from django.urls import reverse
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from cwic.models import OwnerMFA, University
from cwic.owner_mfa055d import verified
from . import business_m09 as svc
from .business_rules_m09 import defaults, forecast, validate, ROLES, COMMERCIAL
from .models import BusinessPolicyM09, AmbassadorAppointmentM12, CommercialLeadM15, AmbassadorApplicationM12, CommercialAgreementM15, CommercialSettlementM15, ScheduledFeatureChangeM11, RewardProgrammeActivationM14, RewardLedgerEntryM14, RewardReviewCaseM14, AnnualProfitShareCloseM14, SettledPaymentEvidenceM13, RewardEvidenceProcessingM14, RewardEvidenceCaptureAttemptM13
from . import recruitment_m12 as recruitment
from . import community_ambassador_m48a as community
from .business_forms_m09 import owner_editor,owner_config


def fresh(request):
    return request.is_secure() and settings.CW_OWNER_MFA_REQUIRED and verified(request,OwnerMFA.objects.filter(user=request.user).first()) and time.time()-request.session['cw_owner_mfa']['at']<=300


def exact_int(value):
    if type(value) is int:return value
    if isinstance(value,str) and value.isascii() and value.isdecimal() and len(value)<=19:return int(value)
    raise ValueError('Integer required')


def do_student(user,data):
    action=data.get('action')
    if action=='accept':svc.respond(user,exact_int(data['appointment']),data['agreement_sha256'])
    elif action=='apply':recruitment.apply(user,data['role'],data['motivation'],data.get('adult_attestation') is True or data.get('adult_attestation')=='yes')
    elif action=='withdraw_application':recruitment.withdraw(user,exact_int(data['application']))
    elif action=='lead':svc.submit_lead(user,exact_int(data['appointment']),data['title'],data['category'],data['description'],exact_int(data['proposed_net_kobo']),policy_revision=data.get('policy_revision'))
    elif action=='withdrawal':
        from .withdrawals_m01 import request_withdrawal
        from .policy_invalidation_m09_r33 import revision
        request_withdrawal(user,exact_int(data['amount_ngn'])*100,data['request_key'],data.get('bank_code'),data.get('account_number'),policy_revision=data.get('policy_revision') or revision())
    else:raise ValueError('Unknown action')


@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def control(request):
    from .owner_views056 import owner
    if not owner(request):return HttpResponseForbidden()
    latest=BusinessPolicyM09.objects.order_by('-pk').first();version,p=svc.current();notice='';projection=None;accounting=None;settlement=None;pricing=None;university_profit=None;university_bank=None;university_commercial=None;university_cost=None
    from .withdrawal_policy_m14 import active_minimum,activate
    minimum_activation,minimum=active_minimum()
    from .personal_policy_m13 import latest as personal_latest, available as personal_available
    personal_activation=personal_latest()
    display_config=latest.configuration if latest else p
    text=json.dumps(display_config,indent=2)
    if request.method=='POST':
        if not fresh(request):return HttpResponseForbidden('Fresh owner MFA required.')
        try:
            action=request.POST.get('action')
            def financial_write(fn,*args,**kwargs):
                from django.db import transaction
                from cwic.owner_mfa055d import locked_owner_write
                with transaction.atomic():
                    if not locked_owner_write(request):raise PermissionError('Owner authorization changed')
                    return fn(*args,**kwargs)
            if action=='community_cohort_configure':
                financial_write(community.configure,request.user,exact_int(request.POST['university_id']),request.POST['region'],exact_int(request.POST['capacity']),request.POST.get('enabled')=='yes',request.POST['reason'],exact_int(request.POST['expected_revision']));return redirect('cw_owner_business_m09')
            elif action=='community_membership_suspend':
                financial_write(community.suspend,request.user,exact_int(request.POST['membership_id']),request.POST['reason']);return redirect('cw_owner_business_m09')
            elif action=='community_membership_lifecycle':
                kind=request.POST['transition']
                if kind=='alumni':
                    from .ambassador_lifecycle_m12 import graduate_member
                    financial_write(graduate_member,request.user,exact_int(request.POST['membership_id']),exact_int(request.POST['expected_revision']),request.POST['reason'])
                else:
                    financial_write(community.lifecycle,request.user,exact_int(request.POST['membership_id']),kind,exact_int(request.POST['expected_revision']),request.POST['reason'],request.POST.get('role','') if kind=='assign' else '',request.POST.get('role_scope','') if kind=='assign' else '')
                return redirect('cw_owner_business_m09')
            elif action=='community_training_credential_issue':
                from .community_credential_m48b import issue
                financial_write(issue,request.user,exact_int(request.POST['membership_id']),exact_int(request.POST['expected_revision']),request.POST['reason']);return redirect('cw_owner_business_m09')
            elif action=='optional_training_credential_issue':
                from .community_credential_m48b import issue_optional
                financial_write(issue_optional,request.user,request.POST['training_kind'],exact_int(request.POST['subject_id']),request.POST['module'],request.POST['expected_digest'],request.POST['reason']);return redirect('cw_owner_business_m09')
            elif action=='appointment_credential_issue':
                from .appointment_credential_m48b import issue as issue_appointment
                financial_write(issue_appointment,request.user,exact_int(request.POST['appointment_id']),request.POST['expected_digest'],request.POST['reason']);return redirect('cw_owner_business_m09')
            elif action=='community_training_credential_revoke':
                from .community_credential_m48b import revoke
                financial_write(revoke,request.user,exact_int(request.POST['credential_id']),exact_int(request.POST['expected_revision']),request.POST['reason']);return redirect('cw_owner_business_m09')
            elif action in ('preview','publish','typed_preview','typed_publish'):
                config=owner_config(request.POST,latest.configuration if latest else p,typed=action.startswith('typed_'))
                display_config=config;text=json.dumps(config,indent=2)
                if action in ('preview','typed_preview'):
                    projection=forecast(config,int(request.POST['subscribers']),int(request.POST['paid_months']),int(request.POST['net_bps']),int(request.POST['annual_cost_kobo']),int(request.POST['tax_bps']))
                else:
                    raw=request.POST.get('effective_at','').strip();when=parse_datetime(raw) if raw else None
                    if raw and when is None:raise ValueError('Invalid effective date')
                    financial_write(svc.publish_owner_configuration,request.user,config,request.POST['reason'],int(request.POST['expected']),when)
                    return redirect('cw_owner_business_m09')
            elif action=='publish_subscription_price_r46':
                from .google_shared_pricing_r46 import publish_price
                financial_write(publish_price,request.user,exact_int(request.POST['expected']),request.POST['intro_price_ngn'],request.POST['monthly_price_ngn'],request.POST.get('intro_enabled'),request.POST['reason'])
                return redirect('cw_owner_business_m09')
            elif action=='cancel_scheduled_policy':
                from .scheduled_policy_m09_r31 import cancel
                cancel(request.user,exact_int(request.POST['schedule_id']),request.POST['reason']);return redirect('cw_owner_business_m09')
            elif action=='activate_personal_policy':
                from .personal_policy_m13 import activate as personal_activate
                financial_write(personal_activate,request.user,exact_int(request.POST['policy']),exact_int(request.POST['activation']),request.POST['reason']);return redirect('cw_owner_business_m09')
            elif action=='activate_withdrawal_minimum':
                financial_write(activate,request.user,exact_int(request.POST['policy']),exact_int(request.POST['activation']),request.POST['reason']);return redirect('cw_owner_business_m09')
            elif action=='reward_inspect':
                from .reward_inspector_m13 import inspect
                settlement=inspect(request.user,request.POST['subscriber'])
            elif action=='capture_evidence':
                from .settled_evidence_m13 import capture
                settlement=capture(request.user,request.POST['provider'],exact_int(request.POST['settlement_id']))
            elif action=='settlement_preview':
                from .business_reconciliation_m17 import review_settlement
                settlement=review_settlement(request.user,request.POST['provider'],exact_int(request.POST['settlement_id']))
            elif action=='provider_history_scan':
                from .provider_history_discovery_m13 import scan_active
                pricing=scan_active(limit=20,pages_per_run=2)
            elif action=='google_history_inventory_r37':
                from .google_history_inventory_r37 import enqueue
                pricing=enqueue(request.user,request.POST['order_ids'])
            elif action=='google_history_inventory_scan_r37':
                from .google_history_inventory_r37 import scan_inventory
                pricing=scan_inventory(limit=10)
            elif action=='paystack_item_fee_scan_r37':
                from .paystack_fee_evidence_r37 import scan_fees
                pricing=scan_fees(limit=10)
            elif action=='google_refund_principal_r37':
                from .google_refund_accounting_r37 import reconcile_batch
                pricing=reconcile_batch(limit=10)
            elif action=='google_refund_bank_r37':
                from .google_refund_accounting_r37 import match_debit
                movement=financial_write(match_debit,request.user,exact_int(request.POST['statement']),[exact_int(x.strip()) for x in request.POST['event_ids'].splitlines() if x.strip()],request.POST['evidence'])
                pricing={'movement':movement.pk,'money_moved':False}
            elif action=='financial_core_audit':
                from .financial_core_m14 import audit_withdrawal_invariants
                pricing=audit_withdrawal_invariants(limit=10000)
            elif action=='provider_price_readback':
                from .provider_prices_m10 import inspect
                pricing=inspect(request.user,request.POST['provider'])
            elif action=='provider_price_reconcile':
                from .provider_prices_m10 import reconcile_provider_price
                pricing=reconcile_provider_price(request.user,request.POST['provider'],exact_int(request.POST['policy']))
            elif action=='provider_price_apply':
                from .provider_prices_m10 import apply_provider_price
                raise ValueError('Payment gateway pricing must be changed manually; use provider readback and reconciliation only')
            elif action=='provider_price_retire_google_migration':
                from .provider_resolution_r34 import retire_unknown_google_migration
                if request.POST.get('attest')!='yes':raise ValueError('Owner evidence attestation required')
                retire_unknown_google_migration(request.user,exact_int(request.POST['policy']),request.POST['evidence'],request.POST['reason'])
                notice='Unknown migration intent retired; no price or subscriber record was changed.'
            elif action=='provider_price_migrate_google':
                from .provider_prices_m10 import migrate_google_legacy
                cutoff=parse_datetime(request.POST['cutoff'])
                if cutoff is None:raise ValueError('Historical cutoff required')
                pricing=migrate_google_legacy(request.user,exact_int(request.POST['policy']),cutoff,request.POST['evidence'],attested=request.POST.get('attest')=='yes')
            elif action=='sync_business_policy':
                from .policy_runtime_m09 import sync_pending
                from .scheduled_policy_m09_r31 import apply_due
                pricing={'activation':apply_due(),'sync':sync_pending(limit=100)}
            elif action=='retry_policy_sync':
                from .policy_runtime_m09 import retry_review
                pricing=retry_review(request.user,exact_int(request.POST['policy']),request.POST.get('consumer','all'),request.POST['reason'])
            elif action=='pricing_compare':
                from .business_reconciliation_m17 import pricing_comparison
                pricing=pricing_comparison(request.user)
            elif action=='university_profit_bank_inventory_m54a':
                from .university_profit_review_m54a import bank_inventory
                university_bank=bank_inventory(request.user,parse_datetime(request.POST['start']),parse_datetime(request.POST['end']))
            elif action=='university_profit_commercial_inventory_m54a':
                from .university_profit_review_m54a import commercial_inventory
                university_commercial=commercial_inventory(request.user,parse_datetime(request.POST['start']),parse_datetime(request.POST['end']))
            elif action=='university_profit_cost_inventory_m54a':
                from .university_profit_review_m54a import cost_inventory
                university_cost=cost_inventory(request.user,parse_datetime(request.POST['start']),parse_datetime(request.POST['end']))
            elif action=='university_profit_inventory_m54a':
                from .university_profit_review_m54a import review
                university_profit=review(request.user,parse_datetime(request.POST['start']),parse_datetime(request.POST['end']))
            elif action=='university_profit_allocate_m54a':
                from .university_profit_review_m54a import review
                university_profit=review(request.user,parse_datetime(request.POST['start']),parse_datetime(request.POST['end']),allocation_json=request.POST['allocations'],methodology_sha256=request.POST['methodology'],expected_inventory=request.POST['inventory'])
            elif action=='university_profit_close_r349':
                from .university_profit_close_r349 import close_month
                financial_write(close_month,request.user,parse_datetime(request.POST['start']),parse_datetime(request.POST['end']),
                    request.POST['methodology'],request.POST['source'],exact_int(request.POST['revision']),
                    request.POST['reason'],request.POST.get('attested')=='yes')
                return redirect('cw_owner_business_m09')
            elif action=='accounting_preview':
                accounting=svc.accounting_preview(parse_datetime(request.POST['start']),parse_datetime(request.POST['end']),int(request.POST['reserve_kobo']))
            elif action=='activate_reward_programme':
                from .financial_core_m14 import activate_programme
                if not version or exact_int(request.POST['policy'])!=version.pk:raise ValueError('Use the current effective policy for a new activation')
                raw=request.POST.get('effective_at','').strip();when=parse_datetime(raw) if raw else None
                if raw and when is None:raise ValueError('Invalid activation date')
                financial_write(activate_programme,request.user,request.POST['programme'],exact_int(request.POST['policy']),exact_int(request.POST['activation']),request.POST.get('enabled')=='yes',request.POST['reason'],when);return redirect('cw_owner_business_m09')
            elif action=='process_reward_evidence':
                from .financial_core_m14 import process_evidence
                settlement=financial_write(process_evidence,exact_int(request.POST['evidence']),retry_review=request.POST.get('retry')=='yes')
            elif action=='reconcile_reward_refunds':
                from .financial_core_m14 import reconcile_refunded_entries
                settlement=financial_write(reconcile_refunded_entries,limit=100)
            elif action=='prepare_profit_close':
                from .financial_core_m14 import prepare_profit_close
                settlement=financial_write(prepare_profit_close,request.user,parse_datetime(request.POST['start']),parse_datetime(request.POST['end']),exact_int(request.POST['reserve_kobo']),request.POST['evidence'])
            elif action=='approve_profit_close':
                from .financial_core_m14 import approve_profit_close
                settlement=financial_write(approve_profit_close,request.user,exact_int(request.POST['id']),json.loads(request.POST['allocations']),request.POST['reason'],attested=request.POST.get('attest')=='yes')
            elif action=='resolve_reward_case':
                from .financial_core_m14 import resolve_review_case
                financial_write(resolve_review_case,request.user,exact_int(request.POST['id']),request.POST['reason']);return redirect('cw_owner_business_m09')
            elif action=='release_held_rewards':
                from .financial_core_m14 import release_held_rewards
                released=financial_write(release_held_rewards,request.user,json.loads(request.POST['entry_ids']),request.POST['reason'])
                settlement=released
            elif action=='application_review':
                financial_write(recruitment.review,request.user,exact_int(request.POST['id']),request.POST['decision'],exact_int(request.POST['score']),request.POST['note'],request.POST.get('age_reviewed')=='yes');return redirect('cw_owner_business_m09')
            elif action=='appoint':
                if request.POST.get('attest')!='yes':raise ValueError('Confirm age and institution review')
                financial_write(svc.appoint,request.user,request.POST['student'],request.POST['role'],request.POST['agreement']);return redirect('cw_owner_business_m09')
            elif action in ('schedule_feature','cancel_feature'):
                from . import scheduled_features_m11 as f
                if action=='cancel_feature':f.cancel(request.user,exact_int(request.POST['id']))
                else:
                    raw=request.POST.get('university','');scope=exact_int(raw) if raw else None
                    if request.POST['enabled'] not in ('yes','no'):raise ValueError('Choose switch value')
                    f.schedule(request.user,request.POST['feature'],scope,request.POST['enabled']=='yes',parse_datetime(request.POST['effective_at']),request.POST['reason'])
                return redirect('cw_owner_business_m09')
            elif action=='invite_selected':
                from .ambassador_roster_m12 import invite_selected
                financial_write(invite_selected,request.user,exact_int(request.POST['id']),request.POST['role'],request.POST['agreement']);return redirect('cw_owner_business_m09')
            elif action=='roster_change':
                from .ambassador_roster_m12 import change
                financial_write(change,request.user,exact_int(request.POST['id']),request.POST['student'],request.POST['role'],request.POST['agreement'],request.POST['kind'],request.POST['reason']);return redirect('cw_owner_business_m09')
            elif action=='roster_replace_reserve':
                from .ambassador_roster_m12 import replace_with_reserve
                financial_write(replace_with_reserve,request.user,exact_int(request.POST['id']),request.POST['agreement'],request.POST['reason']);return redirect('cw_owner_business_m09')
            elif action=='service_transition':
                from .ambassador_lifecycle_m12 import transition
                raw=request.POST.get('service_until','').strip();until=parse_datetime(raw) if raw else None
                if raw and until is None:raise ValueError('Invalid expiry')
                financial_write(transition,request.user,exact_int(request.POST['id']),request.POST['transition'],request.POST['reason'],until);return redirect('cw_owner_business_m09')
            elif action=='end':financial_write(svc.end,request.user,int(request.POST['id']));return redirect('cw_owner_business_m09')
            elif action in ('commercial_sign','commercial_collect','commercial_refund'):
                from . import commercial_collection_m15 as c
                attested=request.POST.get('attest')=='yes'
                if action=='commercial_sign':financial_write(c.sign,request.user,exact_int(request.POST['id']),exact_int(request.POST['amount']),parse_datetime(request.POST['signed_at']),request.POST['evidence'],attested)
                elif action=='commercial_collect':financial_write(c.collect,request.user,exact_int(request.POST['id']),exact_int(request.POST['statement']) if request.POST.get('statement') else None,request.POST['delivery'],request.POST['evidence'],attested,amount_kobo=exact_int(request.POST['amount_kobo']) if request.POST.get('amount_kobo') else None,tax_statement_id=exact_int(request.POST['tax_statement']) if request.POST.get('tax_statement') else None,tax_kobo=exact_int(request.POST.get('tax_kobo','0')),tax_evidence=request.POST.get('tax_evidence',''),direct_cost_statement_id=exact_int(request.POST['direct_cost_statement']) if request.POST.get('direct_cost_statement') else None,direct_cost_kobo=exact_int(request.POST.get('direct_cost_kobo','0')),direct_cost_evidence=request.POST.get('direct_cost_evidence',''),zero_advance_id=exact_int(request.POST['zero_advance']) if request.POST.get('zero_advance') else None)
                else:financial_write(c.refund,request.user,exact_int(request.POST['id']),exact_int(request.POST['statement']),request.POST['evidence'],attested)
                return redirect('cw_owner_business_m09')
            elif action=='promo_create':
                from .promotions_m15 import create_campaign
                financial_write(create_campaign,request.user,code=request.POST['code'],title=request.POST['title'],discount_bps=exact_int(request.POST.get('discount_bps','0')),fixed_discount_kobo=exact_int(request.POST.get('fixed_discount_kobo','0')),budget_kobo=exact_int(request.POST['budget_kobo']),max_redemptions=exact_int(request.POST['max_redemptions']),max_per_user=exact_int(request.POST.get('max_per_user','1')),starts_at=parse_datetime(request.POST['starts_at']),ends_at=parse_datetime(request.POST['ends_at']),reason=request.POST['reason']);return redirect('cw_owner_business_m09')
            elif action=='promo_state':
                from .promotions_m15 import set_campaign_state
                financial_write(set_campaign_state,request.user,exact_int(request.POST['id']),request.POST['state'],request.POST['reason']);return redirect('cw_owner_business_m09')
            elif action=='review':svc.review_lead(request.user,int(request.POST['id']),request.POST['decision'],request.POST['note']);return redirect('cw_owner_business_m09')
            elif action=='bind_business_acquisition_m26a':
                from .business_acquisition_m26a import bind_advertiser
                binding_result=financial_write(bind_advertiser,request.user,exact_int(request.POST['lead_id']),exact_int(request.POST['advertiser_id']),request.POST['business_identity_reference'],request.POST['evidence_sha256'],request.POST['reason'])
                if isinstance(binding_result,dict) and binding_result.get('review_required'):
                    notice='Attribution conflict blocked and recorded for owner review: '+binding_result.get('reason','Review required.')
                elif isinstance(binding_result,dict) and binding_result.get('alias_required'):
                    notice='This business already has an acquisition record. Use that record ID in the verified account-alias form below.'
                else:
                    return redirect('cw_owner_business_m09')
            elif action=='bind_business_acquisition_alias_m26a':
                from .business_acquisition_m26a import bind_advertiser_alias
                binding_result=financial_write(bind_advertiser_alias,request.user,exact_int(request.POST['acquisition_id']),exact_int(request.POST['advertiser_id']),request.POST['evidence_sha256'],request.POST['reason'])
                if isinstance(binding_result,dict) and binding_result.get('review_required'):
                    notice='Advertiser alias conflict blocked and recorded for owner review: '+binding_result.get('reason','Review required.')
                else:
                    return redirect('cw_owner_business_m09')
            elif action=='publish_listing_commission_policy_m26a':
                from .business_acquisition_m26a import publish_listing_policy
                raw=request.POST.get('effective_at','').strip();when=parse_datetime(raw) if raw else None
                if raw and when is None:raise ValueError('Invalid effective date')
                financial_write(publish_listing_policy,request.user,exact_int(request.POST['expected_policy']),exact_int(request.POST['initial_ngn'])*100,exact_int(request.POST['renewal_ngn'])*100,exact_int(request.POST['renewal_limit']),request.POST['reason'],when)
                return redirect('cw_owner_business_m09')
            else:raise ValueError('Invalid action')
        except (ValueError,TypeError,KeyError,PermissionError,ValidationError,ObjectDoesNotExist,IntegrityError,OverflowError,AttributeError):notice='Request rejected. Verify inputs, policy version and account eligibility.'
    from cwic.feature_catalogue056 import SWITCHABLE
    from .financial_core_m14 import ledger_dashboard
    programme_names=('achievement','campus','profit','personal_ledger','unified_withdrawals')
    activation_rows={name:RewardProgrammeActivationM14.objects.filter(programme=name).select_related('policy').order_by('-effective_at','-pk').first() for name in programme_names}
    programme_status=[{'name':name,'activation':activation_rows[name]} for name in programme_names]
    from .ambassador_roster_m12 import vacancy_report
    from .policy_runtime_m09 import status as policy_sync_status, pricing_disclosure, effective_consumer_status
    from .provider_prices_m10 import provider_status
    from .models import CommercialPromotionM15,CommercialPromotionRedemptionM15,ProviderPriceChangeM10,ProviderHistoryObservationM13,ProviderHistoryScanM13
    from .scheduled_policy_m09_r31 import status as scheduled_policy_status,last_result
    from cwic.models import DomainEvent
    from .models import CommerceRecoveryCaseM01, BusinessAcquisitionM26A, BusinessAcquisitionAccountM26A, ListingCommissionPolicyM26A
    from .campaigns_r64 import PREFIX as CAMPAIGN_PREFIX
    current_listing_commission=ListingCommissionPolicyM26A.objects.order_by('-effective_at','-pk').first()
    listing_policy_display=({'id':current_listing_commission.pk,'initial_ngn':current_listing_commission.initial_kobo//100,'renewal_ngn':current_listing_commission.renewal_kobo//100,'renewal_limit':current_listing_commission.renewal_limit,'effective_at':current_listing_commission.effective_at} if current_listing_commission else None)
    listing_policy_history_display=[{'id':row.pk,'initial_ngn':row.initial_kobo//100,'renewal_ngn':row.renewal_kobo//100,'renewal_limit':row.renewal_limit,'effective_at':row.effective_at,'reason':row.reason,'actor':row.actor.email if row.actor_id else 'System seed'} for row in ListingCommissionPolicyM26A.objects.select_related('actor').order_by('-effective_at','-pk')[:20]]
    acquisition_rows=BusinessAcquisitionM26A.objects.select_related('appointment__user','source_lead').prefetch_related('accounts__advertiser','accounts__approved_by').order_by('-pk')[:100]
    acquisition_leads=CommercialLeadM15.objects.filter(state='reviewed',category__in=('advertising','campus_business')).select_related('appointment__user').order_by('-pk')[:100]
    latest_partners={}
    for partner_event in DomainEvent.objects.filter(kind=CAMPAIGN_PREFIX+'partner').order_by('-pk')[:1000]:
        identity=partner_event.payload.get('identity')
        if identity and identity not in latest_partners:
            latest_partners[identity]=partner_event.payload
    approved_advertiser_accounts=[{'identity':identity,'name':payload.get('name')} for identity,payload in latest_partners.items() if payload.get('state')=='approved'][:100]
    m26a_attribution_conflicts=DomainEvent.objects.filter(kind__in=['business.m26a_advertiser_attribution_conflict','business.m26a_business_identity_attribution_conflict','business.m26a_source_lead_attribution_conflict','business.m26a_initial_commission_prior_campaign_scan_bounded','business.m26a_commission_processing_deferred','business.m26a_campaign_commission_reversal_deferred','business.m26a_prior_campaign_prevents_initial_commission','business.m26a_campaign_commission_recovery_scan_bounded']).order_by('-pk')[:50]
    try:
        community_page=community.owner_payload(exact_int(request.GET['community_before']) if 'community_before' in request.GET else None)
        from .appointment_credential_m48b import owner_payload as appointment_records
        community_page.update(appointment_records())
        from .community_credential_m48b import optional_candidates
        community_page.update(optional_candidates(community_page['community_members']))
    except (TypeError,ValueError):return HttpResponse('Invalid membership page.',status=400)
    return render(request,'accounts/business_m09.html',{**community_page,'m26a_attribution_conflicts':m26a_attribution_conflicts,'m26a_listing_policy':listing_policy_display,'m26a_listing_policy_history':listing_policy_history_display,'m26a_acquisitions':acquisition_rows,'m26a_attribution_leads':acquisition_leads,'m26a_advertiser_accounts':approved_advertiser_accounts,'google_refund_events_r37':DomainEvent.objects.filter(kind='finance.google_refund_principal_r37').order_by('-pk')[:50],'google_inventory_cases_r37':CommerceRecoveryCaseM01.objects.filter(provider='google',kind='historical_order_inventory').order_by('-pk')[:50],'scheduled_policy':scheduled_policy_status(),'scheduled_result':last_result(),'notice':notice,'personal_activation':personal_activation,'personal_available':personal_available(),'minimum_activation':minimum_activation,'minimum_kobo':minimum,'configuration':text,'typed_fields':owner_editor(display_config),'current_pricing':pricing_disclosure(),'effective_consumer_status':effective_consumer_status(),'latest':latest,'effective':version,'projection':projection,'university_profit':university_profit,'university_bank':university_bank,'university_commercial':university_commercial,'university_cost':university_cost,'accounting':accounting,'settlement':settlement,'pricing':pricing,'provider_price_status':provider_status(version.pk if version else None),'policy_sync_status':policy_sync_status(version.pk if version else None),'provider_price_changes':ProviderPriceChangeM10.objects.select_related('policy','actor').order_by('-pk')[:20],'promotions':CommercialPromotionM15.objects.select_related('policy').order_by('-pk')[:50],'promotion_redemptions':CommercialPromotionRedemptionM15.objects.select_related('campaign','user','payment').order_by('-pk')[:100],'provider_history_observations':ProviderHistoryObservationM13.objects.select_related('renewal__user').order_by('-pk')[:100],'provider_history_scans':ProviderHistoryScanM13.objects.select_related('renewal__user').order_by('-pk')[:100],'versions':BusinessPolicyM09.objects.order_by('-pk')[:50],'appointments':AmbassadorAppointmentM12.objects.select_related('user','university').order_by('-pk')[:100],'roster_vacancies':vacancy_report(),'leads':CommercialLeadM15.objects.select_related('appointment__user').order_by('-pk')[:100],'applications':AmbassadorApplicationM12.objects.select_related('user','university').order_by('-pk')[:100],'switchable_features':sorted(SWITCHABLE),'feature_schedules':ScheduledFeatureChangeM11.objects.order_by('-pk')[:100],'commercial_agreements':CommercialAgreementM15.objects.select_related('lead').order_by('-pk')[:100],'commercial_settlements':CommercialSettlementM15.objects.select_related('agreement').order_by('-pk')[:100],'commercial_posting_enabled':getattr(settings,'CW_M15_COMMERCIAL_POSTING_ENABLED',False),'roles':ROLES,'universities':University.objects.order_by('name').values('id','name')[:1000], 'financial_core_enabled':getattr(settings,'CW_M14_FINANCIAL_CORE_ENABLED',False),'reward_programmes':programme_names,'reward_activations':activation_rows,'reward_programme_status':programme_status,'reward_dashboard':ledger_dashboard(),'reward_entries':RewardLedgerEntryM14.objects.select_related('beneficiary','appointment','university','policy').order_by('-pk')[:100],'held_reward_entries':RewardLedgerEntryM14.objects.filter(cash_eligible=False).select_related('beneficiary','appointment').order_by('-pk')[:100],'reward_cases':RewardReviewCaseM14.objects.select_related('beneficiary','entry').filter(state='open').order_by('-pk')[:100],'reward_processing':RewardEvidenceProcessingM14.objects.select_related('evidence').order_by('-pk')[:100],'reward_capture_attempts':RewardEvidenceCaptureAttemptM13.objects.order_by('-pk')[:100],'profit_closes':AnnualProfitShareCloseM14.objects.order_by('-pk')[:30],'settled_evidence':SettledPaymentEvidenceM13.objects.order_by('-pk')[:50]})


@never_cache
@login_required(login_url='/join/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def student_page(request):
    from .browser_entitlement_r200 import current_student,snapshot,unchanged
    from django.db import DatabaseError
    try:request.user=current_student(request);before=snapshot(request,request.user)
    except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
    if not svc.verified_student(request.user):return HttpResponseForbidden()
    designated=svc.designated_ambassador(request.user)
    def private_render(context):
        try:
            response=render(request,'accounts/ambassador_m12.html',{'browser_access':before,'browser_mode':'online','community':community.student_payload(request.user),**context})
            current=current_student(request)
            if designated!=svc.designated_ambassador(current) or not unchanged(before,snapshot(request,current)):return HttpResponseForbidden('Account or access changed. Reopen.')
        except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
        return response
    if request.method=='GET' and request.GET.get('download')=='service':
        if not request.is_secure():return HttpResponseForbidden('HTTPS required')
        from .appointment_credential_m48b import private_payload,export_text
        try:
            community._current_student(request.user)
            content=export_text(private_payload(request.user))
            current=current_student(request)
            if not unchanged(before,snapshot(request,current)):return HttpResponseForbidden('Account or access changed. Reopen.')
        except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
        result=HttpResponse(content,content_type='text/plain; charset=utf-8');result['Content-Disposition']='attachment; filename=campus-walk-service-record.txt';result['Cache-Control']='private, no-store';return result
    notice='' 
    if request.method=='POST':
        if not request.is_secure():return HttpResponseForbidden('HTTPS required')
        action=request.POST.get('action','')
        if not designated and action not in ('apply','withdraw_application','community_join','community_leave','community_training_submit','community_credential_share','community_outreach_propose','community_outreach_checkin','community_outreach_withdraw'):
            return HttpResponseForbidden('The Ambassador Centre is available only to appointed ambassadors.')
        from .remote_enforcement_m11_r36 import pending_required
        if action not in ('withdraw_application','community_leave','community_credential_share','community_outreach_withdraw') and pending_required(request.user,{'terms','privacy'}):return redirect('cw_legal_acknowledge_r35')
        try:
            if action=='community_join':
                if set(request.POST)!={'csrfmiddlewaretoken','action','consent_version','consent_sha256','accepted'} or any(len(request.POST.getlist(k))!=1 for k in request.POST):raise ValueError('Invalid membership fields')
                community.join(request.user,request.POST['consent_version'],request.POST['consent_sha256'],request.POST['accepted']=='yes')
            elif action=='community_leave':
                if set(request.POST)!={'csrfmiddlewaretoken','action'} or any(len(request.POST.getlist(k))!=1 for k in request.POST):raise ValueError('Invalid membership fields')
                community.leave(request.user)
            elif action=='community_training_submit':
                from .community_training_m48b import submit
                if set(request.POST)-{'training_context'}!={'csrfmiddlewaretoken','action','module','content_sha256','acknowledged','answer0','answer1','answer2'} or any(len(request.POST.getlist(k))!=1 for k in request.POST):raise ValueError('Invalid training fields')
                submit(request.user,request.POST['module'],request.POST['content_sha256'],[exact_int(request.POST['answer'+str(i)]) for i in range(3)],request.POST['acknowledged']=='yes',request.POST.get('training_context'))
            elif action=='community_outreach_propose':
                from .community_outreach_m48c import propose
                if set(request.POST)!={'csrfmiddlewaretoken','action','kind','scope','title','venue','starts_at','ends_at','capacity'} or any(len(request.POST.getlist(k))!=1 for k in request.POST):raise ValueError('Invalid event proposal fields')
                propose(request.user,request.POST['kind'],request.POST['scope'],request.POST['title'],request.POST['venue'],parse_datetime(request.POST['starts_at']),parse_datetime(request.POST['ends_at']),exact_int(request.POST['capacity']))
            elif action=='community_outreach_checkin':
                from .community_outreach_m48c import attend
                if set(request.POST)!={'csrfmiddlewaretoken','action','event_id','code','consent_sha256','accepted'} or any(len(request.POST.getlist(k))!=1 for k in request.POST):raise ValueError('Invalid check-in fields')
                attend(request.user,exact_int(request.POST['event_id']),request.POST['code'],request.POST['consent_sha256'],request.POST['accepted']=='yes')
            elif action=='community_outreach_withdraw':
                from .community_outreach_m48c import withdraw
                if set(request.POST)!={'csrfmiddlewaretoken','action','event_id'} or any(len(request.POST.getlist(k))!=1 for k in request.POST):raise ValueError('Invalid removal fields')
                withdraw(request.user,exact_int(request.POST['event_id']))
            elif action=='community_credential_share':
                from .community_credential_m48b import share
                if set(request.POST)!={'csrfmiddlewaretoken','action','credential_id','expected_revision','enabled','consent_sha256'} or any(len(request.POST.getlist(k))!=1 for k in request.POST) or request.POST['enabled'] not in ('yes','no'):raise ValueError('Invalid sharing fields')
                share(request.user,exact_int(request.POST['credential_id']),exact_int(request.POST['expected_revision']),request.POST['enabled']=='yes',request.POST['consent_sha256'])
            else:do_student(request.user,request.POST)
            return redirect('cw_student_ambassador_m12')
        except (ValueError,TypeError,KeyError,PermissionError,ObjectDoesNotExist,IntegrityError,ValidationError):notice='Request rejected. Check the current policy, evidence and account eligibility.'
    from .recruitment_m12 import student_application
    if not designated:
        return private_render({
            'is_designated':False,'data':student_application(request.user),
            'roles':ROLES,'notice':notice,'categories':COMMERCIAL,
        })
    from .performance_m12_r12 import private_reports
    from .dashboard_sync_m16 import PolicySnapshotChanged
    from .models import RewardLedgerEntryM14, StudentWithdrawalM01
    from .financial_core_m14 import _entry_net, _allocated
    from .withdrawals_m01 import wallet, enabled, valid_student
    from .withdrawal_policy_m14 import active_minimum
    from .policy_invalidation_m09_r33 import revision
    import uuid
    try:
        data={**svc.appointment_payload(request.user),**student_application(request.user),
              'weekly_reports':private_reports(request.user,request.GET.get('before_week'))}
        data['own_reward_entries']=[{
            'category':row.category,'amount_kobo':row.amount_kobo,'net_kobo':_entry_net(row),
            'amount_ngn':row.amount_kobo//100,'net_ngn':_entry_net(row)//100,
            'allocated_kobo':_allocated(row),'cash_eligible':row.cash_eligible,
            'created_at':row.created_at,
        } for row in RewardLedgerEntryM14.objects.filter(beneficiary=request.user).exclude(source_type__in=('m26a_campaign_commission','m26a_campaign_commission_recovery')).order_by('-pk')[:100]]
        data['withdrawal_wallet']=wallet(request.user)
        data['held_reward_ngn']=data['reward_wallet']['held_reward_kobo']//100
        data['withdrawals_enabled']=enabled() and valid_student(request.user)
        data['withdrawal_minimum_kobo']=active_minimum()[1]
        data['withdrawal_minimum_ngn']=active_minimum()[1]//100
        data['withdrawal_available_ngn']=data['withdrawal_wallet']['available_kobo']//100
        data['withdrawal_policy_revision']=revision()
        data['withdrawal_request_key']=str(uuid.uuid4())
        data['withdrawal_requests']=[{**row,'amount_ngn':row['amount_kobo']//100} for row in StudentWithdrawalM01.objects.filter(referrer=request.user).order_by('-pk').values('id','state','amount_kobo','created_at','destination_bank','destination_last4')[:50]]
        return private_render({
            'is_designated':True,'data':data,'roles':ROLES,'notice':notice,'categories':COMMERCIAL,
        })
    except PolicySnapshotChanged:
        return HttpResponse('Financial policy changed; reload.',status=409)
    except ValueError:
        return HttpResponse('Invalid report page or financial snapshot.',status=400)


@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def student_api(request):
    if not svc.verified_student(request.user):return Response(status=403)
    designated=svc.designated_ambassador(request.user)
    centre=request.query_params.get('centre')=='1'
    if centre and not designated:
        denied=Response({'detail':'This centre is available to appointed ambassadors.'},status=403)
        denied['Cache-Control']='private, no-store'
        return denied
    if request.method=='POST':
        if not request.is_secure():return Response(status=403)
        if not isinstance(request.data,dict):return Response(status=400)
        action=request.data.get('action')
        if not designated and action not in ('apply','withdraw_application'):
            denied=Response({'detail':'The Ambassador Centre is available only to appointed ambassadors.'},status=403)
            denied['Cache-Control']='private, no-store'
            return denied
        from .remote_enforcement_m11_r36 import pending_required
        if action!='withdraw_application' and pending_required(request.user,{'terms','privacy'}):return Response({'detail':'Review current published policies first.'},status=403)
        try:do_student(request.user,request.data)
        except PermissionError:return Response(status=403)
        except (ValueError,TypeError,KeyError,ObjectDoesNotExist,IntegrityError,ValidationError):return Response({'detail':'Request rejected.'},status=400)
    from .recruitment_m12 import student_application
    if not designated:
        result=Response(student_application(request.user))
    else:
        from .performance_m12_r12 import private_reports
        from .dashboard_sync_m16 import PolicySnapshotChanged
        try:result=Response({**svc.appointment_payload(request.user),**student_application(request.user),'weekly_reports':private_reports(request.user,request.GET.get('before_week'))})
        except PolicySnapshotChanged:result=Response({'detail':'Policy changed; refresh.'},status=409)
        except ValueError:result=Response({'detail':'Invalid report page.'},status=400)
    result['Cache-Control']='private, no-store';return result


@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def community_api(request):
    def response(data=None,status=200):
        result=Response(data,status=status);result['Cache-Control']='private, no-store';return result
    if not svc.verified_student(request.user):return response(status=403)
    try:
        if request.method=='POST':
            if not request.is_secure():return response(status=403)
            if not isinstance(request.data,dict):return response(status=400)
            action=request.data.get('action')
            if action=='community_join' and set(request.data)=={'action','consent_version','consent_sha256','accepted'} and type(request.data['accepted']) is bool:
                community.join(request.user,request.data['consent_version'],request.data['consent_sha256'],request.data['accepted'])
            elif action=='community_leave' and set(request.data)=={'action'}:community.leave(request.user)
            elif action=='community_training_submit' and set(request.data)-{'training_context'}=={'action','module','content_sha256','answers','acknowledged'}:
                from .community_training_m48b import submit
                submit(request.user,request.data['module'],request.data['content_sha256'],request.data['answers'],request.data['acknowledged'],request.data.get('training_context'))
            elif action=='community_founding_apply' and set(request.data)=={'action','role','motivation','adult_attestation'} and type(request.data['adult_attestation']) is bool:
                # The existing founding application authority remains the only application writer.
                community._current_student(request.user,joining=True)
                recruitment.apply(request.user,request.data['role'],request.data['motivation'],request.data['adult_attestation'])
            elif action=='community_founding_withdraw' and set(request.data)=={'action','application'} and type(request.data['application']) is int:
                community._current_student(request.user)
                recruitment.withdraw(request.user,request.data['application'])
            elif action=='community_outreach_propose' and set(request.data)=={'action','kind','scope','title','venue','starts_at','ends_at','capacity'}:
                from .community_outreach_m48c import propose
                propose(request.user,request.data['kind'],request.data['scope'],request.data['title'],request.data['venue'],parse_datetime(request.data['starts_at']),parse_datetime(request.data['ends_at']),request.data['capacity'])
            elif action=='community_outreach_checkin' and set(request.data)=={'action','event_id','code','consent_sha256','accepted'}:
                from .community_outreach_m48c import attend
                attend(request.user,request.data['event_id'],request.data['code'],request.data['consent_sha256'],request.data['accepted'])
            elif action=='community_outreach_withdraw' and set(request.data)=={'action','event_id'}:
                from .community_outreach_m48c import withdraw
                withdraw(request.user,request.data['event_id'])
            elif action=='community_credential_share' and set(request.data)=={'action','credential_id','expected_revision','enabled','consent_sha256'}:
                from .community_credential_m48b import share
                share(request.user,request.data['credential_id'],request.data['expected_revision'],request.data['enabled'],request.data['consent_sha256'])
            else:return response({'detail':'Unsupported community membership action.'},400)
        return response(community.student_payload(request.user))
    except PermissionError:return response({'detail':'Current account or consent required.'},403)
    except (ValueError,TypeError,KeyError,ObjectDoesNotExist,IntegrityError,ValidationError):return response({'detail':'Membership request rejected; review current institution, consent or capacity.'},400)
