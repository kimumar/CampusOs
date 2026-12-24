import unittest
from datetime import datetime,timedelta,timezone
from accounts.infra_budget_rules_r96 import budget,fresh,reduced_limit
from accounts.profile_revision_r96 import revision,decision,FIELDS
from campus_pulse.delta_rules_r96 import action,desired

class R96Pure(unittest.TestCase):
    def test_budget_ceiling_and_ledger_floor(self):
        self.assertTrue(budget(300000,100000,100000,0,300000)['admission_allowed'])
        self.assertFalse(budget(300000,100000,100001,0,300000)['admission_allowed'])
        self.assertFalse(budget(0,0,0,500001,0)['admission_allowed'])
        self.assertEqual(budget(100,30,20,0,120)['exposure_kobo'],170)
        self.assertTrue(budget(400000,0,0,0,0)['warning'])
        for bad in (-1,True,0.1):
            with self.assertRaises(ValueError):budget(bad,0,0,0,0)
    def test_observation_freshness(self):
        now=datetime.now(timezone.utc)
        self.assertTrue(fresh(now-timedelta(hours=24),now))
        self.assertFalse(fresh(now-timedelta(hours=24,seconds=1),now))
        self.assertFalse(fresh(now+timedelta(seconds=1),now))
        self.assertFalse(fresh(None,now))
    def test_never_restore_credit(self):
        self.assertEqual(reduced_limit(10,5,1),6)
        self.assertEqual(reduced_limit(6,5,100),6)
        with self.assertRaises(ValueError):reduced_limit(6,7,0)
    def test_profile_revisions_and_replays(self):
        values={key:'' for key in FIELDS};values['pulse_opt_in']=False
        a=revision('test','alice','time',values)
        self.assertNotEqual(a,revision('test','bob','time',values))
        self.assertEqual(decision(values,{'preferred_name':'new'},a,a),'write')
        self.assertEqual(decision(values,{'preferred_name':'new'},a,'é'*64),'conflict')
        self.assertEqual(decision(values,{'preferred_name':''},a,'invalid'),'unchanged')
    def test_delta_cas_and_tombstone(self):
        t='a'*64;other='b'*64
        dead,base=desired({'date':'2026-12-09','operation':'delete','base_revision':t})
        self.assertEqual(dead,(True,0,0))
        self.assertEqual(action((False,3,1),t,dead,base),'write')
        self.assertEqual(action(dead,other,(False,3,1),t),'conflict')
        self.assertEqual(action(dead,other,dead,t),'unchanged')
        for bad in ({'date':'2026-12-09','operation':'delete'}, {'date':'2026-12-09','operation':'delete','base_revision':t,'assigned':5}):
            with self.assertRaises(ValueError):desired(bad)
