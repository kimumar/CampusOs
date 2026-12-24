import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from cwic.autonomous_ops_rules_m17 import observation_key, summarize

class AutonomousOpsRulesTests(unittest.TestCase):
    def test_anomaly_key_is_stable_and_bounded(self):
        args=('finance','overdue',None,'2026-12-07T10:00:00+00:00',2,None)
        self.assertEqual(observation_key(*args),observation_key(*args))
        self.assertEqual(len(observation_key(*args)),len('m17-worker-observation:')+64)
        with self.assertRaises(ValueError):observation_key('finance','running',None,None,0,None)

    def test_summary_never_claims_process_death_or_repairs(self):
        rows=[{'task':'finance','state':'overdue'},{'task':'maintenance','state':'scheduled'}]
        result=summarize(rows,'stale completed cycle')
        self.assertEqual(result['anomaly_tasks'],['finance'])
        self.assertFalse(result['process_death_confirmed'])
        self.assertEqual(result['automatic_restarts'],0)
        self.assertEqual(result['leases_cleared'],0)
        self.assertFalse(result['money_moved'])

    def test_summary_rejects_unbounded_or_malformed_inventory(self):
        with self.assertRaises(ValueError):summarize([{}],'ok')
        with self.assertRaises(ValueError):summarize([{'task':'x','state':'ok'}]*201,'ok')

    def test_supervisor_is_scheduled_and_protected(self):
        auto=(ROOT/'backend/cwic/autopilot052.py').read_text()
        control=(ROOT/'backend/cwic/task_control_m07.py').read_text()
        service=(ROOT/'backend/cwic/autonomous_supervision_m17.py').read_text()
        command=(ROOT/'backend/cwic/management/commands/cwic_supervise_m17.py').read_text()
        self.assertIn("items['autonomous_worker_supervision_m17']",auto)
        self.assertIn("'autonomous_worker_supervision_m17'",control)
        self.assertIn('automatic_restart\': False',service)
        self.assertIn('--loop',command)

if __name__=='__main__':unittest.main()
