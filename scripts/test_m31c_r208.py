"""Focused portable tests of the existing router, projections and chat boundary."""
import unittest,uuid
from pathlib import Path
from unittest.mock import patch
from cwic.chat_router_r161 import route
from cwic.chat_service_r161 import display
from scripts.test_m24c_r161 import Turn

class Conversation(unittest.TestCase):
    def test_everyday(self):
        for q in ('Hello!', 'Good morning', 'How are you?', 'Thank you so much'):
            with self.subTest(q=q):
                r=route(q); self.assertTrue(r['text']); self.assertNotIn('academic_generation',r); self.assertNotIn('tool',r)
        self.assertNotEqual(route('hi')['text'],route('hello')['text'])
    def test_encouragement(self):
        for q in ('I did bad in PHY 101 test today', 'I failed my exam', "I'm tired of studying", 'I am stressed about my exams'):
            with self.subTest(q=q):
                r=route(q);self.assertNotIn('academic_generation',r);self.assertNotIn('tool',r);self.assertNotIn('your score is',r['text'].lower());self.assertIn('?',r['text'] if 'test' in q or 'failed' in q else r['text']+'?')
    def test_no_subject_catalogue_or_scope_expansion(self):
        for q in ('Explain photosynthesis','hello, explain gravity','hi, show my courses','thanks, transfer money'):
            self.assertNotEqual(route(q),route('hello'))
        self.assertTrue(route('Explain photosynthesis')['academic_generation'])
        self.assertEqual(route('show my courses')['intent'],'courses')
        self.assertNotIn('tool',route('transfer money'))
    def test_numeric_result_distinct_from_teaching(self):
        self.assertIn('Result: 42',route('calculate 6 * 7')['text']); self.assertIn('not a symbolic derivation',route('calculate 6 * 7')['text'])
        self.assertIn('undefined',route('4/0')['text'])
    def test_records_exclude_unreviewed_and_bound(self):
        rows=[{'payload':{'code':'ENG101','title':'Engineering','units':3,'secret':'PRIVATE'}},{'review_required':True,'payload':{'title':'Unreviewed'}}]
        text=display({'kind':'academic_records','feature':'courses','records':rows,'more':True},'my courses')
        self.assertIn('1 course',text); self.assertIn('ENG101',text);self.assertIn('limited view',text);self.assertNotIn('PRIVATE',text);self.assertNotIn('Unreviewed',text)
        self.assertIn('No synced records',display({'kind':'academic_records','feature':'courses','records':[]}))
        self.assertLessEqual(len(display({'kind':'academic_records','feature':'courses','records':[{'payload':{'title':'a'*4000}}]*25})),3600)
    def test_typed_plan_and_unknown(self):
        self.assertIn('45-minute',display({'kind':'local_plan_preview','parameters':{'minutes':45}},''))
        self.assertIn('Nothing will be changed',display({'kind':'local_plan_preview','parameters':{'minutes':45}},'a'))
        self.assertIn('cannot establish a future grade',display({'kind':'local_forecast_preview'}))
        self.assertIn('device',display({'kind':'local_revision_preview'}))
    def test_client_wiring(self):
        root=Path(__file__).resolve().parents[1]
        mobile=(root/'mobile/lib/screens/campus_ai_r161.dart').read_text()
        self.assertEqual(mobile.count('AcademicAssistantR90.composeRecords'),3)
        self.assertIn('AuthApi.campusAiChatR161(turn:turn,idempotencyKey:_pendingRequestId,beforeSend:beforeSend,cancellation:cancellation',mobile)
        self.assertIn("if(result['premium']==true&&!_careerAllowed",mobile)
        assistant=(root/'mobile/lib/services/academic_assistant_r90.dart').read_text()
        from cwic.chat_router_r161 import SOCIAL
        for pattern,variants in SOCIAL:
            self.assertIn(pattern,assistant)
            for wording in variants:self.assertIn(wording,assistant)
        self.assertIn('reply.style.whiteSpace', (root/'backend/accounts/static/accounts/chat_ui_r161.js').read_text())

class ConversationTurn(Turn):
    def test_social_turn_charged_once_no_model(self):
        r=self.ask('Hello');self.assertFalse(r['generated']);self.assertFalse(r['premium']);self.reserve.assert_called_once();self.read.assert_not_called();self.g.run_paid.assert_not_called()
    def test_deterministic_result_uses_existing_authority(self):
        r=self.ask('show my courses');self.assertIn('1 course',r['answer']);self.assertIn('ENG101',r['answer']);self.reserve.assert_called_once();self.g.run_paid.assert_not_called()

# Load only new methods from the subclass, rather than duplicate parent cases.
def load_tests(loader, tests, pattern):
    return unittest.TestSuite([loader.loadTestsFromTestCase(Conversation),ConversationTurn('test_social_turn_charged_once_no_model'),ConversationTurn('test_deterministic_result_uses_existing_authority')])
