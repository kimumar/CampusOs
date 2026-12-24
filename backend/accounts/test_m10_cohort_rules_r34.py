from datetime import datetime,timedelta,timezone
import unittest
from .m10_cohort_rules_r34 import renewal_basis

class CohortRules(unittest.TestCase):
    def setUp(self):
        self.end=datetime(2026,12,1,tzinfo=timezone.utc)
        self.order=dict(state="PROCESSED",amount_kobo=100000,intro=False,service_start=self.end,service_end=self.end+timedelta(days=30))
        self.plan={};self.subscription={'lineItems':[{'autoRenewingPlan':self.plan}]}
    def check(self):return renewal_basis(self.order,self.subscription,previous_end=self.end,prior_amount=100000,approved_monthly=70000)
    def test_old_price(self):self.assertEqual(self.check(),'frozen_cohort')
    def test_new_price_requires_applied(self):
        self.order['amount_kobo']=70000
        with self.assertRaises(ValueError):self.check()
    def test_applied_decrease(self):
        self.order['amount_kobo']=70000
        money={'currencyCode':'NGN','units':'700'}
        self.plan.update(recurringPrice=money,priceChangeDetails={'priceChangeState':'APPLIED','priceChangeMode':'PRICE_DECREASE','newPrice':money})
        self.assertEqual(self.check(),'applied_cohort_change')
        self.plan['priceChangeDetails']['priceChangeState']='CONFIRMED'
        with self.assertRaises(ValueError):self.check()
    def test_overlap(self):
        self.order['service_start']-=timedelta(seconds=1)
        with self.assertRaises(ValueError):self.check()
    def test_intro(self):
        self.order['intro']=True
        with self.assertRaises(ValueError):self.check()
    def test_pending_order_cannot_renew(self):
        self.order['state']='PENDING'
        with self.assertRaises(ValueError):self.check()
    def test_wrong_direction_or_unapproved_amount(self):
        self.order['amount_kobo']=70000
        money={'currencyCode':'NGN','units':'700'}
        self.plan.update(recurringPrice=money,priceChangeDetails={'priceChangeState':'APPLIED','priceChangeMode':'PRICE_INCREASE','newPrice':money})
        with self.assertRaises(ValueError):self.check()
        self.plan['priceChangeDetails']['priceChangeMode']='PRICE_DECREASE'
        self.plan['priceChangeDetails']['expectedNewPriceChargeTime']='2027-01-01T00:00:00Z'
        with self.assertRaises(ValueError):self.check()
    def test_applied_price_cannot_be_replaced_with_old_price(self):
        self.plan['priceChangeDetails']={'priceChangeState':'APPLIED','newPrice':{'currencyCode':'NGN','units':'700'}}
        with self.assertRaises(ValueError):self.check()
