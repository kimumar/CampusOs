from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]

class OperationsM07Contract(unittest.TestCase):
    def test_only_known_scheduler_targets(self):
        source=(ROOT/'backend/accounts/worker_owner056y.py').read_text()
        script=source.split("SCRIPT=r'''",1)[1].split("'''",1)[0]
        for name in ('CampusWalk-CampusGigs-Daily','CampusWalk-CampusGigs-Weekly','CampusWalk-CWIC-Autopilot'):
            self.assertIn(name,script)
        for command in ('Disable-ScheduledTask','Enable-ScheduledTask','Start-ScheduledTask'):
            self.assertEqual(script.count(command),1)
        self.assertNotIn('Stop-ScheduledTask',script)
        self.assertNotIn('Stop-Process',script)
        self.assertIn('maintenance.lock',script)
        self.assertIn('IgnoreNew',script)
        self.assertIn("request.POST.get('confirm')!='yes'",source)
        self.assertIn("attempt.status='outcome_unknown'",source)

    def test_no_false_cycle_completion(self):
        source=(ROOT/'backend/cwic/management/commands/cwic_autopilot.py').read_text()
        self.assertLess(source.index('with cycle_lock()'),source.index('token=begin_cycle()'))
        self.assertLess(source.index('result=tick()'),source.index('finish_cycle(token,result)'))
        self.assertNotIn('finally:finish_cycle',source)

    def test_budget_is_not_obsolete(self):
        metrics=(ROOT/'backend/cwic/owner_metrics055c.py').read_text()
        board=(ROOT/'backend/accounts/owner_views056.py').read_text()
        self.assertIn('INFRASTRUCTURE_ACCOUNTS',metrics)
        self.assertIn('total_operating_expense_kobo',board)
        self.assertNotIn('6000000',metrics+board)
