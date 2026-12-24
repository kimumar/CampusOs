import unittest
from accounts.university_ad_config_rules_r176 import DEFAULT,validate,amount,commission,remaining
from accounts.university_ad_pricing_m27a import quote,validate_snapshot
from accounts.executive_action_rules_r176 import validate as action, digest
from accounts.staff_rules_r176 import BUNDLES,staff_authorized
from accounts.business_acquisition_rules_m26a import listing_commission

class OwnerPolicy(unittest.TestCase):
    def test_default(self):
        self.assertEqual(amount(DEFAULT,2),900000)
        self.assertEqual([commission(DEFAULT,700000,n)[0] for n in range(1,7)],[200000,175000,175000,175000,175000,0])
    def test_prospective(self):
        new={**DEFAULT,'base_kobo':900000,'additional_unit_kobo':300000,'days':10,'initial_kobo':150000,'renewal_bps':1800,'renewal_limit':6}
        q=quote([2,1],[1,2],revision=81,config=new)
        self.assertEqual((q['amount_kobo'],q['days'],q['commission_terms']['renewal_limit']),(1200000,10,6))
        self.assertEqual(commission(new,1200000,7),(216000,'renewal'))
        self.assertEqual(remaining(new,7),0)
        self.assertEqual(commission(new,1200000,8),(0,'cap_exhausted'))
        self.assertEqual(quote([1],[1])['amount_kobo'],700000)
    def test_invalid(self):
        for patch in ({'base_kobo':0},{'days':366},{'renewal_bps':10001},{'initial_kobo':800000},{'renewal_limit':121},{'base_kobo':True},{'unknown':1}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):validate({**DEFAULT,**patch})
    def test_quote_revision_immutable(self):
        with self.assertRaises(ValueError):quote([1],[1],config={**DEFAULT,'days':6})
        q=quote([1],[1]);data={'university':1,'university_ids':[1],'university_ad_quote':q,'terms':{'kind':'event','amount_kobo':700000,'days':5}}
        self.assertEqual(validate_snapshot(data),q)
        with self.assertRaises(ValueError):validate_snapshot({**data,'terms':{**data['terms'],'amount_kobo':1}})
    def test_listing_config(self):
        self.assertEqual(action('listing_rate',{'amount_kobo':800000,'days':7})['days'],7)
        self.assertEqual(listing_commission(6,200000,100000,5),(100000,'renewal'))
        self.assertEqual(listing_commission(7,200000,100000,5),(0,'cap_exhausted'))
        with self.assertRaises(ValueError):action('listing_commission',{'initial_kobo':1,'renewal_kobo':1,'renewal_limit':121})
    def test_switches(self):
        self.assertEqual(action('payments',{'website':False,'paystack':True,'google':False})['website'],False)
        for raw in ({'website':1,'paystack':True,'google':True},{'website':True}):
            with self.assertRaises(ValueError):action('payments',raw)
    def test_dormant_staff(self):
        self.assertEqual(len(BUNDLES),6)
        raw={'user_id':'abc','bundles':['finance'],'capabilities':[],'institution_ids':[1],'expires_at':'2027-01-01T00:00:00+00:00','operation':'assign'}
        self.assertTrue(all(x.endswith('.view') for x in action('staff',raw)['capabilities']))
        self.assertFalse(staff_authorized(raw))
        with self.assertRaises(ValueError):action('staff',{**raw,'capabilities':['payout.approve']})
    def test_no_arbitrary_actions(self):
        for name in ('sql','terminal','payout','deploy','delete_account'):
            with self.assertRaises(ValueError):action(name,{})
        with self.assertRaises(ValueError):action('worker',{'worker':'../../x','operation':'start'})
        self.assertNotEqual(digest(DEFAULT),digest({**DEFAULT,'days':6}))

    def test_opay_switch_legacy_and_strict_boolean(self):
        old={'website':True,'paystack':True,'google':False}
        self.assertEqual(action('payments',old),{**old,'opay_sandbox':False})
        self.assertEqual(action('payments',{**old,'opay_sandbox':True}),{**old,'opay_sandbox':True})
        for raw in ({**old,'opay_sandbox':1},{**old,'opay_sandbox':True,'opay_production':True},{**old,'opay_recurring':True}):
            with self.assertRaises(ValueError):action('payments',raw)
