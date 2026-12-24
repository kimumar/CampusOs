import unittest
from datetime import datetime,timedelta,timezone
from copy import deepcopy
from accounts.supervision_rules_r179 import DEFAULT,validate,budget_status,optional_plan,signals,period_keys,fingerprint,operational_signals
from accounts.executive_action_rules_r176 import validate as action
from accounts.ai_transition_rules_r177 import require_transport

class Supervision(unittest.TestCase):
    def test_policy(self):
        self.assertEqual(action('support_policy',deepcopy(DEFAULT)),DEFAULT)
        for patch in ({'optional_generation':True},{'auto_resolve_informational':True},{'defect_min_accounts':4},{'attachment_bytes':2**30},{'retention_days':0},{'priority_categories':['general']},{'priority_categories':[{}]},{'templates':{'general':'<script>'}},{'templates':{'password':'send password'}},{'daily_optional_seconds':3601},{'automated_help':1}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):validate({**DEFAULT,**patch})
        self.assertFalse(validate({**DEFAULT,'automated_help':False})['automated_help'])
    def test_budget(self):
        for v,expected in [(0,'within'),(349999,'within'),(350000,'warning'),(425000,'critical'),(500000,'ceiling'),(500001,'ceiling')]:
            self.assertEqual(budget_status({'projected_kobo':v,'exposure_kobo':v,'admission_allowed':v<=500000},70,85),expected)
        self.assertEqual(budget_status({},70,85),'unavailable_or_blocked')
        self.assertEqual(budget_status({'projected_kobo':0,'exposure_kobo':0,'admission_allowed':False},70,85),'unavailable_or_blocked')
    def test_spare_only(self):
        p=dict(accepted=True,enabled=True,budget='within',resource_ok=True,measured=1000,master=100,free_used=10,queue=0,busy=False,paid_quiet=True,amount=30,free=True,limit=100,used=0,verified_released=40)
        self.assertTrue(optional_plan(**p))
        for patch in ({'accepted':False},{'enabled':False},{'resource_ok':None},{'budget':'warning'},{'paid_quiet':False},{'queue':1},{'busy':True},{'measured':None},{'master':980},{'free_used':80},{'limit':20},{'verified_released':0},{'verified_released':1000},{'amount':True}):
            with self.subTest(patch=patch):self.assertFalse(optional_plan(**{**p,**patch}))
        with self.assertRaises(ValueError):require_transport()
    def test_dedup_privacy_cooldown(self):
        now=datetime(2026,12,12,12,tzinfo=timezone.utc);row={'category':'payment','accounts':5,'tickets':7,'message':'do not leak'}
        out=signals([row,row,{'category':'bug','accounts':4,'tickets':500},{'category':'private name','accounts':20,'tickets':20}],DEFAULT,now,{})
        self.assertEqual(len(out),1);self.assertNotIn('message',out[0]);self.assertTrue(out[0]['new_alert'])
        past={out[0]['fingerprint']:now.isoformat()}
        self.assertFalse(signals([row],DEFAULT,now+timedelta(hours=23),past)[0]['new_alert'])
        self.assertTrue(signals([row],DEFAULT,now+timedelta(hours=24),past)[0]['new_alert'])
        self.assertFalse(signals([row],DEFAULT,now,{out[0]['fingerprint']:'malformed'})[0]['new_alert'])
    def test_cadence(self):
        now=datetime(2026,12,6,23,30,tzinfo=timezone.utc)
        self.assertEqual(period_keys(now),{'daily':'2026-12-07','weekly':'2026-12-07','monthly':'2026-12-01'})
        self.assertEqual(period_keys(datetime(2026,12,31,23,30,tzinfo=timezone.utc))['monthly'],'2027-01-01')
        with self.assertRaises(ValueError):period_keys(datetime(2026,12,12))

    def test_exception_signals(self):
        now=datetime(2026,12,12,12,tzinfo=timezone.utc)
        data={'worker_failure_records':2,'open_high_security_signals':1,'finance_exceptions':{'invalid_journal_entries':1,'raw':'secret'},'resource':{'budget_state':'ceiling'}}
        alerts=operational_signals(data,DEFAULT,now,{})
        self.assertEqual(len(alerts),4);self.assertNotIn('secret',str(alerts))
        prior={x['fingerprint']:x['last_alert_at'] for x in alerts}
        self.assertTrue(all(not x['new_alert'] for x in operational_signals(data,DEFAULT,now+timedelta(hours=1),prior)))
    def test_optional_lane_policy_and_transition(self):
        from unittest.mock import patch
        from cwic import capacity_m27b as c
        from cwic.inference_budget_r158 import optional_authority
        with patch.object(c,'current',return_value=(2,c.DEFAULT)):
            self.assertEqual(c.permit('owner_optional'),2)
        # R182 moved support and Free into the same residual allocation. The
        # coarse policy gate may pass with Free enabled; actual admission still
        # requires a verified residual release, paid quiet and the shared cap.
        with patch.object(c,'current',return_value=(2,{**c.DEFAULT,'free_promo':True})):
            self.assertEqual(c.permit('support_optional'),2)
        self.assertEqual(__import__('cwic.optional_shared_rules_r182',fromlist=['released_seconds']).released_seconds(1000,{'paid_academic':600,'free_promo':100,'career_discovery':100},800),0)
        for p in ({**c.DEFAULT,'shutdown':True},{**c.DEFAULT,'mode':'essential_only'}):
            with patch.object(c,'current',return_value=(2,p)),self.assertRaises(ValueError):c.permit('support_optional')
        with self.assertRaises(ValueError):optional_authority('owner_optional','not-a-principal')
