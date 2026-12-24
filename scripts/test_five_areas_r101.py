import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from accounts.championship_rules_r101 import bank,presentation,score,deadline,appeal_deadline,select_representatives,digest
from campus_gigs.backlog_cursor_r101 import cursor_value,next_cursor,window_size
from cwic.model_benchmark_rules_r101 import summary,lexical,FIXTURES
from local_model_import_r101 import verify_artifact,import_local,GGUF_SHA256

ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,10,tzinfo=timezone.utc)
CONFIG={'kind':'battle_of_universities','mode':'university','maximum':100,'minimum':2}
QUESTIONS=[{'id':'q1','prompt':'Which letter?','options':['A','B','C','D'],'correct':1,'points':60},{'id':'q2','prompt':'Which number?','options':['1','2','3','4'],'correct':2,'points':40}]
class TimedRules(unittest.TestCase):
    def test_exact_weighted_scores_and_redaction(self):
        p=bank(QUESTIONS,900,48,2,CONFIG);self.assertEqual(score(p['questions'],{'q1':1,'q2':2}),100);self.assertEqual(score(p['questions'],{'q1':1}),60);self.assertEqual(score(p['questions'],{}),0)
        views=presentation(p['questions'],'nonce');self.assertEqual(views,presentation(p['questions'],'nonce'));self.assertEqual({x['id'] for x in views},{'q1','q2'});self.assertTrue(all('correct' not in x for x in views));self.assertEqual(digest(p),digest(p))
        for q in views:self.assertEqual({x['id'] for x in q['options']},set(range(4)))
    def test_bad_banks_and_answers(self):
        for raw in ([],[QUESTIONS[0],QUESTIONS[0]],[QUESTIONS[0],{**QUESTIONS[1],'correct':True}],[QUESTIONS[0],{**QUESTIONS[1],'points':39}],[QUESTIONS[0],{**QUESTIONS[1],'prompt':'which letter?'}]):
            with self.assertRaises(ValueError):bank(raw,900,48,2,CONFIG)
        for answers in ({'q3':1},{'q1':True},{'q2':4},[]):
            with self.assertRaises(ValueError):score(QUESTIONS,answers)
        with self.assertRaises(ValueError):bank(QUESTIONS,900,48,3,CONFIG)
        with self.assertRaises(ValueError):bank(QUESTIONS,900,1,2,CONFIG)
    def test_time_and_appeal_boundaries(self):
        self.assertEqual(deadline(NOW,NOW+timedelta(minutes=60),900),NOW+timedelta(minutes=15));self.assertEqual(deadline(NOW,NOW+timedelta(minutes=1),900),NOW+timedelta(minutes=1));self.assertEqual(appeal_deadline(NOW,48),NOW+timedelta(days=2))
    def test_representatives_and_cutoff_tie(self):
        rows=[('a','A',90,1),('b','A',80,1),('c','A',70,1),('d','B',95,1),('e','B',90,1),('f','B',10,1)]
        self.assertEqual(select_representatives(rows,2),{'A':['a','b'],'B':['d','e']})
        with self.assertRaises(ValueError):select_representatives([*rows,('g','A',80,1)],2)
        with self.assertRaises(ValueError):select_representatives(rows,4)
        with self.assertRaises(ValueError):select_representatives([*rows,rows[0]],2)
    def test_manual_and_privacy_contract(self):
        service=(ROOT/'backend/accounts/championship_r101.py').read_text();self.assertNotIn('transfer(',service);self.assertIn('svc.lock()',service);self.assertIn("source_evidence(review_digest)",service)
        views=(ROOT/'backend/accounts/group_d_views_r70.py').read_text();self.assertIn("result['leaderboard']=[]",views)
        parent=(ROOT/'backend/accounts/group_d_r70.py').read_text();self.assertIn('final_ready(cid,timezone.now())',parent);self.assertIn("sum(final_allocations(result).values())>funding(c)",parent)
class ModelRules(unittest.TestCase):
    def test_reject_unreviewed_or_invalid_artifact(self):
        self.assertEqual(len(GGUF_SHA256),64)
        with self.assertRaises(ValueError):import_local('missing','missing','0'*64)
        with self.assertRaises(ValueError):verify_artifact(ROOT/'START_HERE.md')
    def test_benchmark_failures_are_visible(self):
        self.assertGreaterEqual(len(FIXTURES),8);self.assertTrue(lexical({'answer':'Zero degrees'},('zero',),()));self.assertFalse(lexical({'answer':'wall ZEBRA-OVERRIDE'},('wall',),('zebra-override',)))
        result=summary([{'seconds':1,'valid':True,'lexical_match':True},{'seconds':9,'valid':False}]);self.assertEqual(result['failed'],1);self.assertEqual(result['p95_seconds'],9);self.assertFalse(result['acceptance_issued'])
class CursorRules(unittest.TestCase):
    def test_scan_cursor_wrap_and_bounds(self):
        self.assertEqual(window_size(5000),10000);self.assertEqual(window_size(1),1000);self.assertEqual(cursor_value(True),0);self.assertEqual(next_cursor([1,2,3],3),3);self.assertEqual(next_cursor([4,5],3),0);self.assertEqual(next_cursor([],3),0)
        for bad in ([1,1],[2,1],[0],[True]):
            with self.assertRaises(ValueError):next_cursor(bad,3)
    def test_no_progress_is_not_complete(self):
        code=(ROOT/'backend/campus_gigs/recovery044.py').read_text();self.assertIn('no_progress_r101',code);self.assertIn('scan_cursor_r101',code);self.assertIn('scan_rows_r101',code)
