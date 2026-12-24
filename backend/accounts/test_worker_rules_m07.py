import unittest
from datetime import datetime, timedelta, timezone
from .worker_rules_m07 import allowed_action,checkpoint_health,INFRASTRUCTURE_CAP_KOBO,INFRASTRUCTURE_ACCOUNTS


class WorkerRulesM07(unittest.TestCase):
    def test_start_pause_idle_only(self):
        for action in ('start','pause'):
            self.assertTrue(allowed_action(action,{'valid':True,'enabled':True,'state':'Ready'}))
            for state in ('Running','Queued','Disabled','Unknown'):
                self.assertFalse(allowed_action(action,{'valid':True,'enabled':True,'state':state}))

    def test_resume_only_verified_disabled(self):
        self.assertTrue(allowed_action('resume',{'valid':True,'enabled':False,'state':'Disabled'}))
        self.assertFalse(allowed_action('resume',{'valid':True,'enabled':True,'state':'Ready'}))
        self.assertFalse(allowed_action('resume',{'valid':False,'enabled':False,'state':'Disabled'}))

    def test_maintenance_rejects_all_mutations(self):
        for action in ('start','pause','resume','stop','unknown'):
            self.assertFalse(allowed_action(action,{'valid':True,'enabled':True,'state':'Ready'},True))

    def test_missing_invalid_and_unknown_action(self):
        for row in (None,{}, {'valid':1,'enabled':True,'state':'Ready'}):
            self.assertFalse(allowed_action('start',row))
        self.assertFalse(allowed_action('execute',{'valid':True,'enabled':True,'state':'Ready'}))

    def test_checkpoint_measurement(self):
        now=datetime(2026,12,6,tzinfo=timezone.utc)
        self.assertEqual(checkpoint_health('running',None,now-timedelta(seconds=180),now),('recent checkpoint',180))
        self.assertEqual(checkpoint_health('running',None,now-timedelta(seconds=181),now),('checkpoint stale or blocked',181))
        self.assertEqual(checkpoint_health('running',None,now+timedelta(seconds=1),now),('not measured',None))
        self.assertEqual(checkpoint_health('running',None,now.replace(tzinfo=None),now),('not measured',None))
        self.assertEqual(checkpoint_health('failed',now,now,now),('finished',None))

    def test_infrastructure_budget_scope(self):
        self.assertEqual(INFRASTRUCTURE_CAP_KOBO,5000*100)
        self.assertEqual(INFRASTRUCTURE_ACCOUNTS,{'hosting_expense','api_expense','software_expense'})
