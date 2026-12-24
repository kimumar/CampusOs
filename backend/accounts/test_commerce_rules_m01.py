import copy
import unittest
from datetime import datetime,timezone,timedelta
from .commerce_rules_m01 import reward_kobo,account_binding,parse_google,valid_plan,token_digest,PRODUCT,BASE_PLAN,INTRO_OFFER

class CommerceRulesM01(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,6,tzinfo=timezone.utc)
        self.binding=account_binding('synthetic-secret','student-a')
        self.record={'testPurchase':{},'externalAccountIdentifiers':{'obfuscatedExternalAccountId':self.binding},'subscriptionState':'SUBSCRIPTION_STATE_ACTIVE','acknowledgementState':'ACKNOWLEDGEMENT_STATE_PENDING','lineItems':[{'productId':PRODUCT,'offerDetails':{'basePlanId':BASE_PLAN,'offerId':INTRO_OFFER},'expiryTime':(self.now+timedelta(days=30)).isoformat(),'autoRenewingPlan':{'autoRenewEnabled':True},'latestSuccessfulOrderId':'GPA.test'}]}
    def parsed(self,record=None,allowed=True):return parse_google(record if record is not None else self.record,self.binding,intro_allowed=allowed,now=self.now)
    def test_approved_commission_schedule(self):
        values=[reward_kobo(i,30000 if i==1 else 100000,live=True,eligible=True,partner=False) for i in range(1,7)]
        self.assertEqual(values,[5000,20000,20000,20000,0,0]);self.assertEqual(sum(values),65000)
    def test_no_sandbox_partner_or_ineligible_commission(self):
        for live,eligible,partner in [(False,True,False),(True,False,False),(True,True,True)]:self.assertEqual(reward_kobo(1,30000,live=live,eligible=eligible,partner=partner),0)
    def test_amount_and_period_types_fail_closed(self):
        for period,amount in [(0,30000),(1,100000),(2,30000),(True,30000),(1,True)]:self.assertEqual(reward_kobo(period,amount,live=True,eligible=True,partner=False),0)
    def test_google_valid_test_receipt(self):
        data=self.parsed();self.assertTrue(data['test']);self.assertTrue(data['access']);self.assertFalse(data['ack']);self.assertTrue(data['intro'])
    def test_live_classified_not_test(self):
        del self.record['testPurchase'];self.assertFalse(self.parsed()['test'])
    def test_mismatched_account(self):
        self.record['externalAccountIdentifiers']['obfuscatedExternalAccountId']='other'
        with self.assertRaises(ValueError):self.parsed()
    def test_invalid_product_base_offer_and_type(self):
        for key,value in [('productId','other'),('offerDetails',{'basePlanId':'quarterly'}),('offerDetails',{'basePlanId':BASE_PLAN,'offerId':'other'}),('autoRenewingPlan',None)]:
            record=copy.deepcopy(self.record);record['lineItems'][0][key]=value
            with self.assertRaises(ValueError):self.parsed(record)
    def test_intro_not_allowed(self):
        with self.assertRaises(ValueError):self.parsed(allowed=False)
    def test_cancelled_keeps_valid_period(self):
        self.record['subscriptionState']='SUBSCRIPTION_STATE_CANCELED';self.assertTrue(self.parsed()['access'])
    def test_hold_pause_pending_expired_no_access(self):
        for state in ('ON_HOLD','PAUSED','PENDING','EXPIRED','PENDING_PURCHASE_CANCELED'):
            self.record['subscriptionState']='SUBSCRIPTION_STATE_'+state;self.assertFalse(self.parsed()['access'])
    def test_expired_active_no_access(self):
        self.record['lineItems'][0]['expiryTime']=self.now.isoformat();self.assertFalse(self.parsed()['access'])
    def test_naive_date_denied(self):
        self.record['lineItems'][0]['expiryTime']='2027-01-01T00:00:00'
        with self.assertRaises(ValueError):self.parsed()
    def test_multiple_lines_denied(self):
        self.record['lineItems']*=2
        with self.assertRaises(ValueError):self.parsed()
    def test_binding_and_token_hash(self):
        self.assertEqual(len(self.binding),64);self.assertNotEqual(self.binding,account_binding('synthetic-secret','student-b'));self.assertEqual(len(token_digest('synthetic-token')),64)
        for token in ('',None,'with space','x'*2049):
            with self.assertRaises(ValueError):token_digest(token)
    def test_plan_exact_monthly_ngn_standard(self):
        plan={'plan_code':'PLN_fixture','amount':100000,'currency':'NGN','interval':'monthly'}
        self.assertTrue(valid_plan(plan,code='PLN_fixture'))
        for key,value in [('amount',30000),('amount',True),('currency','USD'),('interval','yearly'),('plan_code','other')]:
            self.assertFalse(valid_plan(dict(plan,**{key:value}),code='PLN_fixture'))

    def test_pending_without_expiry(self):
        self.record['subscriptionState']='SUBSCRIPTION_STATE_PENDING'
        del self.record['lineItems'][0]['expiryTime']
        self.record['lineItems'][0].pop('latestSuccessfulOrderId',None)
        result=self.parsed();self.assertIsNone(result['expiry']);self.assertFalse(result['access'])
