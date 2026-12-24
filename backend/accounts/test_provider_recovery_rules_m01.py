import unittest
from datetime import datetime,timezone,timedelta
from .provider_recovery_rules_m01 import unique_plan,unique_agreement,recover_agreement_identity,linked_identity,reservation_transition,renewal_can_post
from .commerce_rules_m01 import token_digest

class ProviderRecoveryRules(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,6,tzinfo=timezone.utc)
        self.plan={'name':'Campus Walk Plus Monthly fixture','domain':'live','plan_code':'PLN_fixture','amount':100000,'currency':'NGN','interval':'monthly'}
        self.agreement={'domain':'live','customer':{'id':5,'customer_code':'CUS_fixture'},'plan':self.plan,'authorization':{'authorization_code':'AUTH_fixture'},'amount':100000,'start':int(self.now.timestamp()),'subscription_code':'SUB_fixture'}
        self.expected=dict(customer_id=5,customer_code='CUS_fixture',plan='PLN_fixture',authorization='AUTH_fixture',start=self.now)
    def plan_code(self,rows):return unique_plan(rows,name=self.plan['name'],mode='live')
    def test_exact_plan(self):self.assertEqual(self.plan_code([self.plan]),'PLN_fixture')
    def test_no_plan(self):self.assertIsNone(self.plan_code([]))
    def test_no_duplicate_plan(self):
        with self.assertRaises(ValueError):self.plan_code([self.plan,self.plan])
    def test_plan_mismatch(self):
        for changes in ({'amount':30000},{'domain':'test'},{'currency':'USD'},{'interval':'weekly'},{'invoice_limit':1}):
            with self.assertRaises(ValueError):self.plan_code([dict(self.plan,**changes)])
    def test_recover_exact_agreement(self):self.assertEqual(unique_agreement([self.agreement],**self.expected),'SUB_fixture')
    def test_agreement_absent_ambiguous(self):
        for rows in ([],[self.agreement,self.agreement]):
            with self.assertRaises(ValueError):unique_agreement(rows,**self.expected)
    def test_agreement_wrong_identity(self):
        for changes in ({'customer':{'id':6,'customer_code':'CUS_fixture'}},{'authorization':{'authorization_code':'AUTH_other'}},{'start':int(self.now.timestamp())+2},{'amount':30000},{'domain':'test'}):
            with self.assertRaises(ValueError):unique_agreement([dict(self.agreement,**changes)],**self.expected)
    def test_linked_identity(self):self.assertEqual(linked_identity(token_digest('new-token'),'old-token',1,1,sandbox=False),token_digest('old-token'))
    def test_cross_account_rejected(self):
        with self.assertRaises(ValueError):linked_identity(token_digest('new-token'),'old-token',2,1,sandbox=False)
    def test_test_predecessor_rejected(self):
        with self.assertRaises(ValueError):linked_identity(token_digest('new-token'),'old-token',1,1,sandbox=True)
    def test_self_link_rejected(self):
        with self.assertRaises(ValueError):linked_identity(token_digest('old-token'),'old-token',1,1,sandbox=False)
    def test_pending_stays_open(self):self.assertEqual(reservation_transition('open',bound_digest='',digest='a',paid_order=False,cancelled=False),'open')
    def test_pending_completes(self):self.assertEqual(reservation_transition('open',bound_digest='a',digest='a',paid_order=True,cancelled=False),'consumed')
    def test_pending_cancel(self):self.assertEqual(reservation_transition('open',bound_digest='a',digest='a',paid_order=False,cancelled=True),'cancelled')
    def test_other_token_cannot_release(self):
        with self.assertRaises(ValueError):reservation_transition('open',bound_digest='a',digest='b',paid_order=False,cancelled=True)
    def test_already_closed_reservation(self):
        with self.assertRaises(ValueError):reservation_transition('consumed',bound_digest='a',digest='a',paid_order=True,cancelled=False)
    def test_renewal_period_anchor(self):
        args=dict(paid=self.now,earliest=self.now,now=self.now,paid_until=self.now,previous_end=self.now)
        self.assertTrue(renewal_can_post(**args));self.assertFalse(renewal_can_post(**dict(args,paid_until=self.now+timedelta(days=30))))
        self.assertFalse(renewal_can_post(**dict(args,now=self.now+timedelta(days=2))))
        self.assertFalse(renewal_can_post(**dict(args,paid=self.now-timedelta(days=2))))
    def test_legacy_agreement_across_plan_rotation(self):
        expected=dict(self.expected);expected.pop('plan')
        self.assertEqual(recover_agreement_identity([self.agreement],**expected),('SUB_fixture','PLN_fixture'))
        rotated=dict(self.agreement,plan=dict(self.plan,plan_code='PLN_rotated'),subscription_code='SUB_rotated')
        with self.assertRaises(ValueError):recover_agreement_identity([self.agreement,rotated],**expected)
        self.assertEqual(recover_agreement_identity([self.agreement,rotated],pinned_plan='PLN_fixture',**expected),('SUB_fixture','PLN_fixture'))
    def test_pinned_agreement_never_substitutes_other_plan(self):
        expected=dict(self.expected);expected.pop('plan')
        with self.assertRaises(ValueError):recover_agreement_identity([self.agreement],pinned_plan='PLN_other',**expected)
