"""Portable rule and integration-source tests; native ORM tests staged separately."""
import unittest
from pathlib import Path
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from cwic.worker_recovery_rules_r111 import task_identity, ordered_tasks, cycle_outcome, loop_retry_seconds, claim_time
ROOT=Path(__file__).resolve().parents[1]
class WorkerRecoveryRules(unittest.TestCase):
    def setUp(self):self.now=datetime(2026,12,10,tzinfo=timezone.utc)
    def test_priority_and_oldest_due(self):
        tasks={'old':(60,None),'new':(60,None),'critical':(60,None),'fresh':(60,None)}
        due={'old':self.now-timedelta(hours=2),'new':self.now-timedelta(minutes=1)}
        self.assertEqual([x[0] for x in ordered_tasks(tasks,due,self.now,lambda n:0 if n=='critical' else 1)],['critical','old','new','fresh'])
    def test_no_false_success(self):
        for result in ({},{'a':'paused'}):self.assertEqual(cycle_outcome(result)[0],'idle')
        for result in ({'a':'ok','b':'failed'},{'a':'stale_claim'},{'a':'deferred_low_disk'},{'a':'interrupted'},{'a':'skipped_existing_worker'},{'a':{}},{'a':'unexpected'}):self.assertEqual(cycle_outcome(result)[0],'partial')
        self.assertEqual(cycle_outcome({'a':'ok'}),('success',{'ok':1}))
    def test_exception_outcome(self):
        for exc in ('WorkerStop','TaskStop','KeyboardInterrupt','SystemExit'):self.assertEqual(cycle_outcome(None,exc)[0],'interrupted')
        self.assertEqual(cycle_outcome(None,'OperationalError')[0],'failed')
    def test_retry_bounded(self):
        self.assertEqual([loop_retry_seconds(i) for i in range(1,9)],[5,10,20,40,80,160,300,300])
        for value in (0,-1,True,1.1):
            with self.assertRaises(ValueError):loop_retry_seconds(value)
    def test_clock_guard(self):
        self.assertEqual(claim_time(self.now-timedelta(hours=1),self.now),self.now)
        self.assertEqual(claim_time(self.now+timedelta(seconds=1),self.now),self.now)
        with self.assertRaises(ValueError):claim_time(self.now+timedelta(minutes=1),self.now)
    def test_receipt_identity_includes_every_fence(self):
        row=SimpleNamespace(task='task',lease_id='lease',lease_fencing_token=2,lease_host='h',lease_host_fencing_token=3)
        a=task_identity(row);row.lease_fencing_token+=1;self.assertNotEqual(task_identity(row),a)
        self.assertEqual(a,dict(handler='task',lease='lease',fencing_token=2,host_id='h',host_fencing_token=3))
    def test_task_receipt_order_and_atomicity(self):
        text=(ROOT/'backend/cwic/task_control_m07.py').read_text()
        self.assertIn('@transaction.atomic\ndef claim',text)
        self.assertIn('@transaction.atomic\ndef complete_claim',text)
        self.assertIn('@transaction.atomic\ndef release_claim',text)
        self.assertLess(text.index('lease_fencing_token=F('),text.index('start_receipt(row,at)'))
        self.assertLess(text.index("finish_receipt(current,finished,'success',next_due="),text.index('current.last_success=finished'))
        track=text.split('def track(',1)[1].split('@transaction.atomic\ndef claim',1)[0]
        self.assertIn('mark_returned(event.pk,returned)',track);self.assertNotIn("status='success'",track)
    def test_legacy_aliases_do_not_fake_success(self):
        for name in ('daily','weekly'):
            self.assertNotIn('with tracked(', (ROOT/f'backend/campus_gigs/management/commands/gigs_{name}_refresh.py').read_text())
        self.assertIn('report_outcome(event.status)',(ROOT/'backend/campus_gigs/management/commands/gigs_autonomous042.py').read_text())
    def test_cooperative_stop_not_event_failure(self):
        text=(ROOT/'backend/cwic/event_delivery056.py').read_text()
        self.assertIn('if isinstance(exc,WorkerStop):raise',text)
        self.assertIn('if row.lease_until<=timezone.now()',text)
    def test_loop_retry_does_not_replay_direct_call(self):
        for name in ('cwic_autopilot','cwic_host_supervisor_m17'):
            text=(ROOT/f'backend/cwic/management/commands/{name}.py').read_text()
            self.assertIn('except (OperationalError, InterfaceError)',text);self.assertIn('loop_retry_seconds(failures)',text)
    def test_push_cursor_commits_before_send(self):
        text=(ROOT/'backend/cwic/push054.py').read_text().split('# Persist consumption before external delivery.',1)[1]
        self.assertLess(text.index('state.save('),text.index('if send('))
    def test_receipt_does_not_delete_evidence(self):
        text=(ROOT/'backend/cwic/worker_receipts_r111.py').read_text();self.assertNotIn('.delete(',text)
        self.assertIn('handler_returned',text);self.assertIn("status='abandoned'",text)
