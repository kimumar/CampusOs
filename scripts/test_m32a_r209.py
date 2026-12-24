"""Scoped multi-turn context tests; actual router and turn boundary, mocked ORM."""
import unittest
from pathlib import Path
from cwic.chat_router_r161 import route
from scripts.test_m24c_r161 import Turn

class Context(unittest.TestCase):
    def test_immediate_typed_repeat(self):
        for intent,tool in [('courses','academic.courses.read'),('timetable','academic.timetable.read'),('tasks','academic.planner.read')]:
            with self.subTest(intent=intent):
                self.assertEqual(route('show them again',intent)['tool'],tool)
    def test_duration_resolution(self):
        self.assertEqual(route('Make it 30 minutes', 'mission')['args'],{'mode':'mission','minutes':30})
        self.assertEqual(route('45 mins instead','rescue')['args']['minutes'],45)
        self.assertNotIn('tool',route('30 minutes','courses'))
        self.assertNotIn('tool',route('repeat that','mission'))
    def test_new_feature_wins(self):
        self.assertEqual(route('what about timetable','courses')['intent'],'timetable')
        self.assertEqual(route('and my tasks','timetable')['intent'],'tasks')
    def test_missing_context_and_unsupported_dates(self):
        for q in ('why','what next?','yes','explain that','show me more','what about the moon','repeat that'):
            r=route(q);self.assertNotIn('tool',r);self.assertNotIn('academic_generation',r)
        r=route('what about next week','timetable');self.assertNotIn('tool',r);self.assertIn('not a confirmed dated calendar',r['text'])
    def test_no_private_context_inheritance(self):
        for intent in ('financial_subscription','financial_withdrawals','gigs','opportunities'):
            for q in ('repeat that','show them again','yes','continue','more'):
                r=route(q,intent);self.assertNotIn('tool',r);self.assertNotIn('academic_generation',r)
    def test_mixed_and_adversarial(self):
        for q in ('Explain gravity and show my courses','show my courses and timetable','show my friend’s courses','what about another student’s timetable','what about the moon','what about deleting everything','what about deleting my courses','and transfer money'):
            r=route(q,'courses');self.assertNotIn('tool',r);self.assertNotIn('academic_generation',r)
        self.assertTrue(route('Explain photosynthesis','courses')['academic_generation'])
        for bad in ({},[1],True,99):
            with self.assertRaises(ValueError):route('show them again',bad)
    def test_clients_send_only_hint(self):
        root=Path(__file__).resolve().parents[1]
        mob=(root/'mobile/lib/screens/campus_ai_r161.dart').read_text(); web=(root/'backend/accounts/static/accounts/chat_ui_r161.js').read_text()
        self.assertIn('ChatHistoryR161.requestContext(v.state,id,q,limit:contextLimit)',mob)
        self.assertIn('previous:v.requestContext(state,id,q,contextLimit())',web)
        self.assertNotIn("whereType<String>().toList():last?['intent']",mob)
        self.assertIn('previous==intent?last:null',mob)
        self.assertIn("result['minutes']!=null?'$answer\\n$local'",mob)

class ContextTurn(Turn):
    def test_followup_is_fresh_read_and_single_debit(self):
        r=self.ask('show them again','courses');self.assertIn('ENG101',r['answer']);self.reserve.assert_called_once();self.read.assert_called_once();self.g.run_paid.assert_not_called()
    def test_untrusted_context_cannot_restore_permission(self):
        from cwic.assistant_contract_r136 import Authority
        self.auth=Authority('u','2',frozenset({'guidance'}))
        r=self.ask('show them again','courses');self.assertIsNone(r['intent']);self.assertIsNone(r['destination']);self.read.assert_not_called();self.g.run_paid.assert_not_called()
    def test_ambiguous_request_no_read_or_generation(self):
        r=self.ask('yes','courses');self.assertIsNone(r['intent']);self.assertFalse(r['generated']);self.read.assert_not_called();self.g.run_paid.assert_not_called();self.reserve.assert_called_once()
    def test_legacy_multiple_hints_do_not_select_prior(self):
        import sys
        from types import ModuleType
        from unittest.mock import patch, Mock
        capacity=ModuleType('cwic.capacity_m27b');capacity.current=lambda:(0,{'context_plus':3,'context_free':1});capacity.sampled_logical_metric=Mock()
        with patch.dict(sys.modules,{'cwic.capacity_m27b':capacity}):
            r=self.ask('show them again',['courses','tasks']);self.assertIsNone(r['intent']);self.read.assert_not_called()
            with self.assertRaises(ValueError):self.ask('again',['courses',None])

def load_tests(loader, tests, pattern):
    return unittest.TestSuite([loader.loadTestsFromTestCase(Context),*(ContextTurn(name) for name in ('test_followup_is_fresh_read_and_single_debit','test_untrusted_context_cannot_restore_permission','test_ambiguous_request_no_read_or_generation','test_legacy_multiple_hints_do_not_select_prior'))])
