import unittest
from types import SimpleNamespace
from .commercial_rules_m01 import eligible_for_intro, verified_intro_can_activate
from .plan_rules056 import availability, catalogue, new_sale_price

class CommercialRulesM01(unittest.TestCase):
    def config(self, **overrides):
        return SimpleNamespace(**(dict(monthly_intro_price_ngn=300, monthly_price_ngn=1000, quarterly_price_ngn=2700, monthly_sales_enabled=True, quarterly_sales_enabled=True) | overrides))
    def test_first_price_and_renewal(self):
        self.assertEqual(new_sale_price(self.config(), 'monthly', intro_eligible=True), 300)
        self.assertEqual(new_sale_price(self.config(), 'monthly'), 1000)
    def test_catalogue_no_quarterly_purchase(self):
        self.assertFalse(availability(self.config())['quarterly'])
        self.assertEqual(catalogue(self.config(), intro_eligible=True)[0]['price_ngn'], 300)
        with self.assertRaises(ValueError): new_sale_price(self.config(), 'quarterly')
    def test_sales_pause(self):
        cfg = self.config(monthly_sales_enabled=False)
        self.assertFalse(catalogue(cfg, intro_eligible=True)[0]['enabled'])
        with self.assertRaises(ValueError): new_sale_price(cfg, 'monthly', intro_eligible=True)
    def test_invalid_price(self):
        for bad in (0, -1, True, None, '300'):
            with self.subTest(bad=bad), self.assertRaises(ValueError): new_sale_price(self.config(monthly_intro_price_ngn=bad), 'monthly', intro_eligible=True)
    def test_intro_requires_verified_new_purchaser(self):
        good = dict(active=True, verified=True, complimentary=False, prior_paid=False)
        self.assertTrue(eligible_for_intro(**good))
        for key in good:
            self.assertFalse(eligible_for_intro(**(good | {key: not good[key]})))
    def test_quote_activation(self):
        good = dict(prior_paid=False, provider_confirmed=True, quoted=300, amount=300)
        self.assertTrue(verified_intro_can_activate(**good))
        for bad in (dict(prior_paid=True), dict(provider_confirmed=False), dict(amount=1000), dict(quoted=None), dict(quoted=True)):
            self.assertFalse(verified_intro_can_activate(**(good | bad)))
