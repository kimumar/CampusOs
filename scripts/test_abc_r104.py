"""Portable negative and positive tests; no live calls or ORM claims."""
import unittest
from datetime import datetime,timedelta,timezone
from io import BytesIO
from pathlib import Path
from accounts.academic_sync_rules_r98 import decision
from accounts.championship_rules_r101 import submission_retry
from cwic.bounded_read_r97 import bounded_model_body
ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,10,tzinfo=timezone.utc)

class SyncRestore(unittest.TestCase):
    def test_zero_revision_tombstone_fails_closed(self):
        self.assertEqual(decision(0,True,{'id':'a'},0,None,False,{'id':'a'}),'conflict')
    def test_zero_revision_live_history_requires_review(self):
        self.assertEqual(decision(0,False,{'id':'a'},0,None,False,{'id':'a'}),'conflict')
        self.assertEqual(decision(0,False,None,0,None,False,{'id':'a'}),'write')
    def test_clock_and_pagination_wiring(self):
        source=(ROOT/'backend/accounts/academic_sync_r98.py').read_text()
        self.assertIn("Greatest(F('revision'),maximum)+1",source)
        self.assertIn("filter(n__gt=1).exists()",source)
        self.assertIn("resync_required",source)

class Receipts(unittest.TestCase):
    def args(self):return dict(attempt=1,plan=2,identity='a',answers={'q':1},points=10,started=NOW,submitted=NOW+timedelta(seconds=2),deadline=NOW+timedelta(seconds=10),recorded=NOW+timedelta(seconds=3))
    def prior(self):return dict(attempt=1,plan=2,identity='a',answers={'q':1},points=10)
    def test_existing_receipt_and_new_attempt(self):
        self.assertTrue(submission_retry(self.prior(),**self.args()))
        self.assertFalse(submission_retry(None,**self.args()))
    def test_conflicting_replays_and_history(self):
        for k,v in [('attempt',3),('plan',3),('identity','b'),('answers',{}),('points',0)]:
            with self.assertRaises(ValueError):submission_retry({**self.prior(),k:v},**self.args())
        for k,v in [('submitted',NOW+timedelta(seconds=10)),('recorded',NOW),('started',NOW+timedelta(seconds=3))]:
            with self.assertRaises(ValueError):submission_retry(self.prior(),**{**self.args(),k:v})
    def test_mobile_freezes_payload(self):
        source=(ROOT/'mobile/lib/screens/championship_attempt_r101.dart').read_text()
        self.assertIn('Map<String,int>.unmodifiable(answers)',source)
        self.assertIn("'answers':submittedAnswers!",source)
        self.assertIn('Retry unchanged submission',source)

class ModelBody(unittest.TestCase):
    def test_stream_size_and_exact_body(self):
        self.assertEqual(bounded_model_body(BytesIO(b'abc'),3),b'abc')
        with self.assertRaises(ValueError):bounded_model_body(BytesIO(b'abcd'),3)
    def test_stream_deadline(self):
        ticks=iter([0,0,0,30])
        with self.assertRaises(TimeoutError):bounded_model_body(BytesIO(b'abc'),3,clock=lambda:next(ticks))
    def test_compatibility_adapter(self):
        class Response:
            def read(self,n):return b'abc'
        self.assertEqual(bounded_model_body(Response(),3),b'abc')
        with self.assertRaises(ValueError):bounded_model_body(Response(),2)

class FinanceWiring(unittest.TestCase):
    def test_bulk_audit_and_duplicate_guards(self):
        source=(ROOT/'backend/accounts/campaign_finance_r65.py').read_text()
        for token in ('Missing or reused campaign bank movement','Award invoice, identity or independent evidence mismatch',"prefetch_related('lines').in_bulk",'used_movements','award_rows'):
            self.assertIn(token,source)
        self.assertNotIn('transfer(',source)
