import unittest
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from .closure_rules_r40 import assert_order_transition,restrict_features

class ClosureR40(unittest.TestCase):
    def setUp(self):
        self.data=dict(tax_kobo=0,developer_net_kobo=60000,refund_kobo=0,state='PROCESSED',event_at=datetime(2026,12,8,tzinfo=timezone.utc))
        self.old=SimpleNamespace(**self.data)
    def test_exact_replay_and_newer_refund(self):
        assert_order_transition(self.old,self.data)
        assert_order_transition(self.old,dict(self.data,event_at=self.old.event_at+timedelta(seconds=1),refund_kobo=1000,state='PARTIALLY_REFUNDED'))
    def test_same_event_conflict_and_stale_event(self):
        for delta in (dict(developer_net_kobo=59999),dict(event_at=self.old.event_at-timedelta(seconds=1)),dict(state='REFUNDED',refund_kobo=70000)):
            with self.assertRaises(ValueError):assert_order_transition(self.old,dict(self.data,**delta))
    def test_refund_cannot_regress(self):
        old=SimpleNamespace(**dict(self.data,refund_kobo=70000,state='REFUNDED'))
        for delta in (dict(state='PROCESSED',refund_kobo=70000),dict(state='PARTIALLY_REFUNDED',refund_kobo=69999)):
            with self.assertRaises(ValueError):assert_order_transition(old,dict(self.data,event_at=old.event_at+timedelta(seconds=1),**delta))
    def test_parent_switch_and_children(self):
        f={'account':True,'academics':True,'pulse':True,'connect':True,'connect_integration':True,'worklife':True}
        tiers={'academics':'academic','pulse':'academic','connect_integration':'academic','worklife':'free'}
        result=restrict_features(f,tiers,{'academics'})
        for key in ('academics','pulse','connect_integration'):self.assertFalse(result[key])
        self.assertTrue(result['account']);self.assertTrue(result['worklife']);self.assertTrue(f['academics'])
    def test_child_and_connect_switch(self):
        result=restrict_features({'academics':True,'connect':True,'connect_integration':True},{},{'courses','connect'})
        self.assertNotIn('courses',result);self.assertTrue(result['academics']);self.assertFalse(result['connect_integration'])
    def test_no_entitlement_escalation(self):
        result=restrict_features({'academics':False,'pulse':False},{'pulse':'academic'},set())
        self.assertNotIn('courses',result);self.assertFalse(result['pulse'])
        self.assertTrue(restrict_features({'academics':False,'pulse':True},{'pulse':'free'},set())['pulse'])
