import unittest
from .business_rules_m09 import defaults, forecast
from .pricing_m09_r30 import standard_paid_amount
from .commerce_rules_m01 import reward_kobo
from .personal_policy_rules_m13 import supported_policy
from .business_forms_m09 import owner_editor

class ApprovedPricingR30(unittest.TestCase):
    def test_approved_price_and_frozen_terms(self):
        p=supported_policy(defaults());self.assertEqual((p['intro_price_kobo'],p['monthly_price_kobo']),(30000,70000))
        self.assertEqual(forecast(p,1,12,10000,0,0)['gross_kobo'],800000)
        self.assertEqual(p['minimum_payout_kobo'],100000)
        self.assertFalse({'intro_price_kobo','monthly_price_kobo'} & {f['key'] for f in owner_editor(p)})
        for amount in (70000,100000):
            self.assertTrue(standard_paid_amount(amount,intro=False))
            self.assertEqual(reward_kobo(2,amount,live=True,eligible=True,partner=False),20000)
        self.assertFalse(standard_paid_amount(50000,intro=False))
        self.assertFalse(standard_paid_amount(70000,intro=True))
        self.assertFalse(standard_paid_amount(True,intro=True))
        self.assertEqual(reward_kobo(2,70000,live=False,eligible=True,partner=False),0)
        self.assertEqual(reward_kobo(2,50000,live=True,eligible=True,partner=False),0)
