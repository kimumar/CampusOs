"""R113 portable behavioral checks; no provider calls or live state."""
import sqlite3
import unittest
from pathlib import Path
from types import SimpleNamespace
from contextvars import ContextVar
from contextlib import closing
from cwic.worker_write_fence_r110 import drain_returning, BufferedReturningCursor
from cwic.worker_receipts_r111 import recovery_disposition
from cwic.worker_recovery_rules_r111 import handler_outcome, receipt_summary, cycle_outcome
from campus_gigs.parallel046 import fetch_group
ROOT=Path(__file__).resolve().parents[1]

def read(path):return (ROOT/path).read_text()

class AuditRepairs(unittest.TestCase):
    def test_actual_sqlite_returning_commit_and_fetch(self):
        with closing(sqlite3.connect(':memory:',isolation_level=None)) as db:
            db.execute('CREATE TABLE t(id INTEGER PRIMARY KEY, name TEXT)')
            db.execute('BEGIN')
            wrapper=SimpleNamespace(cursor=db.cursor())
            wrapper.cursor.execute("INSERT INTO t(name) VALUES ('a'),('b'),('c') RETURNING id")
            drain_returning({'cursor':wrapper})
            db.commit() # previously failed before rows were consumed
            self.assertEqual(wrapper.cursor.fetchone(),(1,))
            self.assertEqual(wrapper.cursor.fetchmany(1),[(2,)])
            self.assertEqual(wrapper.cursor.fetchall(),[(3,)])
            wrapper.cursor.execute('SELECT COUNT(*) FROM t')
            self.assertEqual(wrapper.cursor.fetchone(),(3,))
    def test_sqlite_returning_drain_rollback(self):
        with closing(sqlite3.connect(':memory:',isolation_level=None)) as db:
            db.execute('CREATE TABLE t(id INTEGER PRIMARY KEY)');db.execute('BEGIN')
            wrapper=SimpleNamespace(cursor=db.execute('INSERT INTO t DEFAULT VALUES RETURNING id'))
            drain_returning({'cursor':wrapper});db.rollback()
            self.assertEqual(db.execute('SELECT COUNT(*) FROM t').fetchone()[0],0)
    def test_discovery_stays_in_parent_context(self):
        generation=ContextVar('generation',default=None);generation.set('parent')
        self.assertEqual(fetch_group([1,2],lambda n:(generation.get(),n)),[(('parent',1),None),(('parent',2),None)])
        for path in ('backend/campus_gigs/engine036.py','backend/campus_gigs/recovery044.py'):
            self.assertNotIn('process_results(',read(path))
    def test_worker_stop_not_swallowed(self):
        class WorkerStop(RuntimeError):pass
        calls=[]
        def fetch(x):calls.append(x);raise WorkerStop()
        with self.assertRaises(WorkerStop):fetch_group([1,2],fetch)
        self.assertEqual(calls,[1])
    def test_recovery_never_replays_completed_or_uncertain(self):
        self.assertEqual(recovery_disposition({'handler_started':False,'handler_returned':False}),'retry')
        for value in ({},{'handler_started':True},{'handler_returned':True}):self.assertEqual(recovery_disposition(value),'review')
        self.assertEqual(recovery_disposition({'handler_started':True,'handler_returned':True,'result_interval':60,'result_summary':{'sent':1},'result_outcome':'success'}),'finalize')
    def test_semantic_outcomes(self):
        for value in ({'failed':2},{'source_errors':1},{'status':'partial'},{'errors':['error']}):self.assertEqual(handler_outcome(value),'partial')
        self.assertEqual(handler_outcome({'enabled':False}),'idle')
        self.assertEqual(handler_outcome({'attempted':0,'sent':0}),'idle')
        self.assertEqual(handler_outcome({'deferred_budget':True}),'deferred')
        self.assertEqual(cycle_outcome({'a':'partial'})[0],'partial')
        self.assertEqual(cycle_outcome({'a':'review_required'})[0],'partial')
    def test_receipt_summary_does_not_copy_private_values(self):
        compact,digest=receipt_summary({'sent':1,'email':'private@example.test','body':'secret'})
        self.assertEqual(compact,{'recovered_summary':True,'sent':1});self.assertEqual(len(digest),64)
        self.assertNotEqual(digest,receipt_summary({'sent':2})[1])
    def test_retention_credit_before_external_and_no_locked_send(self):
        s=read('backend/accounts/retention_push_m08.py').split("result['attempted']+=1",1)[1]
        self.assertLess(s.index("reserve('fcm_wake')"),s.index('credentials()'))
        self.assertLess(s.index('credentials()'),s.index('if send('));self.assertNotIn('transaction.atomic()',s)
    def test_restore_replacement_after_proof(self):
        s=read('backend/cwic/restore_r109.py').split('def get_finish',1)[1].split('def logout_refresh',1)[0]
        self.assertLess(s.index('verify_authentication_response(credential='),s.index('TrustedDevice.objects.filter(pk=row.device_id'))
        self.assertLess(s.index('TrustedDevice.objects.filter(pk=row.device_id'),s.index('tokens=start_session'))
    def test_budget_admission_not_bypassed(self):
        for name,gate in [('search038.py','reserve(provider)'),('careerjet044.py','reserve("careerjet")'),('discovery_jooble.py','reserve("jooble")')]:
            s=read('backend/campus_gigs/'+name);self.assertLess(s.index('check_budget=False'),s.index(gate));self.assertLess(s.index(gate),s.index('with build_opener'))
        s=read('backend/campus_gigs/safety036.py');self.assertLess(s.index('require_optional_budget()'),s.index('conn.request('))
    def test_reapproval_counter_preserved(self):
        s=read('backend/accounts/provider_credit_r94.py').split('if not created:',1)[1]
        self.assertNotIn('row.consumed=',s);self.assertNotIn('.delete(',s);self.assertIn('hard_cap_confirmed=False',s)
    def test_browser_epoch_is_security_only(self):
        s=read('backend/accounts/models.py')
        self.assertIn('def _get_session_auth_hash(self, secret=None)',s);self.assertIn('self._rotate_browser_epoch(using)',s)
        self.assertIn('browser_security_epoch=uuid.uuid4()',s)
