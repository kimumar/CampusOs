import unittest
from .paystack_live_rules_m01 import subscription_identity
from .provider_recovery_rules_m01 import agreement_match
from .business_rules_m09 import defaults, subscription_sync_action
from .financial_core_rules_m14 import personal_commission_hold_required


class DynamicPaystackPriceTests(unittest.TestCase):
    def setUp(self):
        self.subscription={
            'domain':'live','subscription_code':'SUB_history1','amount':120000,
            'customer':{'id':123,'email':'student@example.test','customer_code':'CUS_history1'},
            # The current plan catalogue has moved to ₦1,000 while this subscriber
            # retains the provider-confirmed ₦1,200 cohort amount.
            'plan':{'plan_code':'PLN_monthly1','amount':100000,'currency':'NGN','interval':'monthly'},
        }
    def test_historical_subscription_amount_survives_catalogue_price_change(self):
        self.assertEqual(subscription_identity(self.subscription,expected_code='SUB_history1',
            email='student@example.test',plan='PLN_monthly1',amount_kobo=120000),'CUS_history1')
    def test_wrong_subscription_amount_rejected(self):
        with self.assertRaises(ValueError):
            subscription_identity(self.subscription,expected_code='SUB_history1',
                email='student@example.test',plan='PLN_monthly1',amount_kobo=100000)
    def test_unverified_legacy_readback_requires_real_positive_amount(self):
        self.assertEqual(subscription_identity(self.subscription,expected_code='SUB_history1',
            email='student@example.test',plan='PLN_monthly1',amount_kobo=None),'CUS_history1')
        bad=dict(self.subscription,amount=0)
        with self.assertRaises(ValueError):
            subscription_identity(bad,expected_code='SUB_history1',email='student@example.test',
                plan='PLN_monthly1',amount_kobo=None)

    def test_recovery_match_preserves_historical_amount(self):
        row=dict(self.subscription,authorization={'authorization_code':'AUTH_history1'},
            start='2026-12-01T00:00:00Z')
        from datetime import datetime, timezone
        self.assertTrue(agreement_match(row,customer_id=123,customer_code='CUS_history1',
            plan='PLN_monthly1',authorization='AUTH_history1',
            start=datetime(2026,12,1,tzinfo=timezone.utc),amount_kobo=120000))


class SubscriptionPolicySyncTests(unittest.TestCase):
    def test_mismatch_without_both_provider_confirmations_is_review(self):
        p=defaults();p['monthly_price_kobo']=120000
        self.assertEqual(subscription_sync_action(p,30000,100000,{}),'review')
        self.assertEqual(subscription_sync_action(p,30000,100000,{'google':'confirmed'}),'review')
    def test_confirmed_provider_pair_can_apply(self):
        p=defaults();p['monthly_price_kobo']=120000
        self.assertEqual(subscription_sync_action(p,30000,100000,
            {'google':'confirmed','paystack':'migration_requested'}),'apply_confirmed')
    def test_matching_prices_are_ready_and_sales_pause_disables(self):
        p=defaults()
        self.assertEqual(subscription_sync_action(p,30000,70000,{}),'ready')
        p['new_sales_enabled']=False
        self.assertEqual(subscription_sync_action(p,30000,100000,{}),'disable')


class PersonalLedgerHoldTests(unittest.TestCase):
    def test_unreleased_or_missing_ledger_entry_is_held_after_activation(self):
        self.assertTrue(personal_commission_hold_required(ledger_active=True,entry_exists=False,cash_eligible=False))
        self.assertTrue(personal_commission_hold_required(ledger_active=True,entry_exists=True,cash_eligible=False))
    def test_released_entry_is_withdrawable_and_legacy_mode_is_unchanged(self):
        self.assertFalse(personal_commission_hold_required(ledger_active=True,entry_exists=True,cash_eligible=True))
        self.assertFalse(personal_commission_hold_required(ledger_active=False,entry_exists=False,cash_eligible=False))


if __name__=='__main__':unittest.main()


class SamePriceProviderReviewR21Tests(unittest.TestCase):
    def test_partial_catalogue_mutation_blocks_even_when_local_prices_match(self):
        p=defaults()
        for states in ({'google':'review'},{'google':'confirmed'},{'google':'confirmed','paystack':'applying'}):
            self.assertEqual(subscription_sync_action(p,30000,70000,states),'review')
        self.assertEqual(subscription_sync_action(p,30000,70000,{'google':'confirmed','paystack':'confirmed'}),'ready')
