#!/usr/bin/env python3
"""Portable M26A rule and source-contract tests; no Django runtime required."""
import importlib.util
import pathlib
import unittest
from datetime import datetime, timezone, timedelta

ROOT = pathlib.Path(__file__).resolve().parents[1]
RULE_PATH = ROOT / 'backend/accounts/business_acquisition_rules_m26a.py'
spec = importlib.util.spec_from_file_location('business_acquisition_rules_m26a', RULE_PATH)
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)


class M26ARuleTests(unittest.TestCase):
    def test_identity_reference_is_normalized_and_only_digest_returned(self):
        first = rules.identity_digest('BIZ-2026-ABC-12345')
        second = rules.identity_digest('biz 2026 abc 12345')
        self.assertEqual(first, second)
        self.assertEqual(len(first), 64)
        self.assertNotIn('ABC', first)
        with self.assertRaises(ValueError):
            rules.identity_digest('123')

    def test_product_routing_prevents_commission_stacking(self):
        self.assertEqual(rules.product_type('campus_business', 17), 'listing')
        self.assertEqual(rules.product_type('event', 17), 'university_ad')
        self.assertEqual(rules.product_type('event', None), 'listing')
        self.assertIsNone(rules.product_type('employer', 17))

    def test_lc02_default_schedule_and_configurable_safety_cap(self):
        self.assertEqual(rules.listing_commission(1, 200000, 100000, 4), (200000, 'initial'))
        for ordinal in range(2, 6):
            self.assertEqual(rules.listing_commission(ordinal, 200000, 100000, 4), (100000, 'renewal'))
        self.assertEqual(rules.listing_commission(6, 200000, 100000, 4), (0, 'cap_exhausted'))
        with self.assertRaises(ValueError):
            rules.listing_commission(2, 200000, 100000, 121)

    def test_uad02_initial_payment_is_zero_and_renewal_is_25_percent(self):
        start = datetime(2026, 12, 1, 8, tzinfo=timezone.utc)
        end = datetime(2027, 4, 1, 8, tzinfo=timezone.utc)
        self.assertEqual(rules.university_ad_commission(900000, 1, start, None, None), (0, start, None, 'initial'))
        paid, window_start, window_end, reason = rules.university_ad_commission(900000, 2, start + timedelta(days=30), start, end)
        self.assertEqual((paid, window_start, window_end, reason), (225000, start, end, 'renewal'))

    def test_uad02_window_ends_at_four_calendar_month_boundary(self):
        start = datetime(2026, 12, 1, 8, tzinfo=timezone.utc)
        end = datetime(2027, 4, 1, 8, tzinfo=timezone.utc)
        paid, _, _, reason = rules.university_ad_commission(900000, 2, end, start, end)
        self.assertEqual((paid, reason), (0, 'window_expired'))

    def test_refund_reversal_is_cumulative_and_idempotent(self):
        target, delta = rules.proportional_reversal(900000, 225000, 450000, 0)
        self.assertEqual((target, delta), (112500, 112500))
        self.assertEqual(rules.proportional_reversal(900000, 225000, 450000, 112500), (112500, 0))
        self.assertEqual(rules.proportional_reversal(900000, 225000, 900000, 112500), (225000, 112500))
        with self.assertRaises(ValueError):
            rules.proportional_reversal(900000, 225000, 950000, 0)


class M26ASourceContractTests(unittest.TestCase):
    def read(self, path):
        return (ROOT / path).read_text(encoding='utf-8')

    def test_existing_m14_ledger_is_the_only_commission_ledger(self):
        source = self.read('backend/accounts/business_acquisition_m26a.py')
        self.assertIn('create_accrual(', source)
        self.assertIn('reverse_accrual(', source)
        self.assertIn("category='commercial_commission'", source)
        self.assertIn("source_type='m26a_campaign_commission_recovery'", source)
        self.assertIn('def reconcile_campaign_refund_safely', source)
        self.assertNotIn('class M26AWallet', source)
        self.assertNotIn('class M26APayout', source)

    def test_settlement_hooks_cover_direct_approval_and_grouped_bank_settlement(self):
        for path in ('backend/accounts/campaigns_r64.py', 'backend/accounts/campaign_finance_r65.py', 'backend/accounts/campaign_settlement_r67.py'):
            source = self.read(path)
            self.assertIn('process_campaign_settlement_safely', source)
            self.assertIn('reconcile_campaign_refund_safely', source)

    def test_commission_claim_requires_complete_verified_campaign_funding(self):
        source = self.read('backend/accounts/business_acquisition_m26a.py')
        self.assertIn('campaigns.funding(row.payload)', source)
        self.assertIn('finance.contract(campaign_identity)', source)
        self.assertIn("payload__operation__in=('receive', 'provider_receive', 'provider_allocate')", source)
        self.assertIn("collected != invoice.payload['total_kobo']", source)
        self.assertIn('returned', source)
        self.assertIn('select_for_update()', source)

    def test_m15_signed_commercial_agreements_do_not_stack_a_second_m26a_claim(self):
        source = self.read('backend/accounts/business_acquisition_m26a.py')
        self.assertIn("row.payload.get('agreement')", source)
        self.assertIn("row.payload.get('state') not in ('approved', 'paused', 'closed')", source)
        self.assertIn('return None', source)
        m15 = self.read('backend/accounts/commercial_collection_m15.py')
        self.assertIn('collection_lines(amount,row.rate_bps,eligible)', m15)
        self.assertIn("category='commercial_commission'", m15)

    def test_explicit_targeting_transition_starts_new_product_sequence_without_resetting_existing_product(self):
        source = self.read('backend/accounts/business_acquisition_m26a.py')
        self.assertIn('A renewal can change from a non-targeted event listing', source)
        self.assertIn('product_type=product', source)
        self.assertIn('_has_prior_paid_product_campaign(acquisition, product, campaign_identity, settled_at)', source)

    def test_non_designated_browser_and_api_do_not_receive_centre_data(self):
        source = self.read('backend/accounts/business_views_m09.py')
        self.assertIn("if not designated and action not in ('apply','withdraw_application')", source)
        self.assertIn("if centre and not designated", source)
        self.assertIn('if not designated:\n        result=Response(student_application(request.user))', source)
        self.assertIn("'campaign_commissions':campaign_commissions_for(user)", self.read('backend/accounts/business_m09.py'))

    def test_owner_attribution_and_versioned_policy_are_wired(self):
        views = self.read('backend/accounts/business_views_m09.py')
        owner_template = self.read('backend/accounts/templates/accounts/business_m09.html')
        models = self.read('backend/accounts/models.py')
        migration = self.read('backend/accounts/migrations/0069_m26a_business_acquisition_commissions.py')
        self.assertIn('bind_business_acquisition_m26a', views)
        self.assertIn('bind_business_acquisition_alias_m26a', views)
        self.assertIn('publish_listing_commission_policy_m26a', views)
        self.assertIn('business_identity_reference', owner_template)
        self.assertIn('Add another verified advertiser account', owner_template)
        self.assertIn('class BusinessAcquisitionM26A', models)
        self.assertNotIn('business_identity_reference', models)
        self.assertIn('business_identity_digest', models)
        self.assertIn('class BusinessAcquisitionAccountM26A', models)
        self.assertIn('class ListingCommissionPolicyM26A', models)
        self.assertIn('class BusinessCampaignCommissionClaimM26A', models)
        self.assertIn('migrations.RunPython(seed_listing_policy', migration)

    def test_ambassador_web_experience_preserves_existing_workflows(self):
        template = self.read('backend/accounts/templates/accounts/ambassador_m12.html')
        for marker in ('Review and accept agreement', 'Submit a non-binding commercial lead',
                       'Founding recruitment', 'weekly_reports', 'subscription_evidence.items',
                       'withdraw_application', 'Request a withdrawal', 'campaign_commissions'):
            self.assertIn(marker, template)

    def test_alias_account_and_university_target_changes_preserve_attribution(self):
        service = self.read('backend/accounts/business_acquisition_m26a.py')
        campaigns = self.read('backend/accounts/campaigns_r64.py')
        self.assertIn('def same_verified_business', service)
        self.assertIn('def _has_prior_paid_product_campaign', service)
        self.assertIn("same_acquisition = same_verified_business(prior.payload['partner'], actor.pk)", campaigns)
        self.assertIn("if prior and terms['kind'] in LISTING_KINDS and same_acquisition:", campaigns)

    def test_m15_signed_agreements_are_excluded_to_prevent_commission_stacking(self):
        service = self.read('backend/accounts/business_acquisition_m26a.py')
        self.assertIn("row.payload.get('agreement')", service)
        self.assertIn("campaign_identity=models.CharField(max_length=32,unique=True)", self.read('backend/accounts/models.py'))
        self.assertIn("category='commercial_commission'", service)

    def test_future_university_price_and_random_rotation_not_implemented_in_m26a(self):
        matrix = self.read('handoff/M26A_FROZEN_MATRIX_R166_PREBUILD.md')
        self.assertIn('UAD01 and UAD03 remain future assigned work', matrix)
        self.assertIn('do not implement them in M26A', matrix)

    def test_financial_assistant_read_adapters_remain_read_only_after_m26b(self):
        # M26B explicitly superseded the original M26A absence assertion. Keep
        # its security purpose: no payout/action tool or arbitrary account input.
        from cwic.chat_router_r161 import route
        from cwic.assistant_contract_r136 import TOOLS
        for phrase,tool in (('show my referral earnings','finance.referrals.read'),('what are my ambassador commissions?','finance.commissions.read')):
            decision=route(phrase)
            self.assertEqual(decision.get('tool'),tool)
            self.assertEqual(decision.get('args'),{})
            self.assertFalse(TOOLS[tool].confirms)
        self.assertTrue(all(not spec.confirms and not spec.fields for name,spec in TOOLS.items() if name.startswith('finance.')))
        self.assertIn('Build M26B fully.',self.read('handoff/APPROVED_BUILD_UNITS_R135.md'))

    def test_mobile_ambassador_centre_uses_server_designation_and_shows_commissions(self):
        screen = self.read('mobile/lib/screens/ambassador_m16_screen.dart')
        api = self.read('mobile/lib/services/auth_api.dart')
        self.assertIn('AuthApi.canOpenAmbassadorCentre', screen)
        self.assertIn('AuthApi.ambassadorM16', screen)
        self.assertIn('campaignCommissionCard()', screen)
        self.assertIn("rows('campaign_commissions')", screen)
        self.assertIn('if(!canOpenAmbassadorCentre)', api)
        self.assertIn("'centre':'1'", api)

    def test_owner_attribution_and_policy_mutations_require_fresh_mfa(self):
        views = self.read('backend/accounts/business_views_m09.py')
        self.assertIn('@csrf_protect', views)
        self.assertIn('if not fresh(request):return HttpResponseForbidden', views)
        self.assertIn('CW_OWNER_MFA_REQUIRED', views)
        self.assertIn('verified(request,OwnerMFA.objects.filter(user=request.user).first())', views)

    def test_commission_projection_is_scoped_to_the_acquiring_ambassador(self):
        source = self.read('backend/accounts/business_acquisition_m26a.py')
        self.assertIn('acquisition__appointment__user=user', source)
        self.assertIn('def campaign_commissions_for(user, limit=100):', source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
