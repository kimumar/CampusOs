"""Portable M50A partial checkpoint: composed typed reads and literal arithmetic."""
import unittest
from cwic.chat_router_r161 import route
import test_m24c_r161 as inherited
from cwic.assistant_contract_r136 import Authority

class ComposedRouting(unittest.TestCase):
    def test_aliases(self):
        self.assertEqual(route('Abeg show my cources')['intent'],'courses')
        self.assertEqual(route('wetin be my timetabel')['intent'],'timetable')
        self.assertEqual(route('make am 90 mins','tomorrow')['args']['minutes'],90)
    def test_bounded(self):
        steps=route('show my courses and calculate 2+2 and plan my study for tomorrow for 60 minutes')['composed_steps']
        self.assertEqual([x['kind'] for x in steps],['read','numeric','preview'])
        self.assertEqual(steps[-1]['args']['minutes'],60)
        for q in ['show my courses and show my tasks and calculate 2+2 and calculate 4+4','show my courses and plan my study for tomorrow','show my courses and delete my tasks','show my courses and not show my tasks','show my courses and show my courses','show my courses and plan my study today for 60 minutes and plan my study tomorrow for 90 minutes']:
            self.assertNotIn('composed_steps',route(q),q)
            self.assertNotIn('tool',route(q),q)
    def test_literal_condition(self):
        self.assertEqual(route('if 2 < 3 then calculate 2+3')['composed_steps'][0]['kind'],'numeric')
        self.assertEqual(route('if 3 < 2 then calculate 2+3')['composed_steps'][0]['kind'],'skipped')
    def test_legacy_generation_boundary(self):
        self.assertTrue(route('calculate 3+4 and explain gravity')['academic_generation'])

class ComposedTurn(inherited.Turn):
    def test_mixed_one_core(self):
        r=self.ask('show my courses and calculate 2+2')
        self.assertIn('ENG101',r['answer']);self.assertIn('Result: 4',r['answer'])
        self.reserve.assert_called_once();self.read.assert_called_once();self.g.run_paid.assert_not_called()
        self.assertFalse(r['generated']);self.assertIsNone(r['destination'])
    def test_prevalidate_permissions(self):
        r=self.ask('show my courses and show my tasks')
        self.assertIn('unavailable',r['answer']);self.read.assert_not_called()
    def test_prevalidate_arithmetic(self):
        r=self.ask('show my courses and calculate 1/0')
        self.assertIn('undefined',r['answer']);self.read.assert_not_called()
    def test_changed_access(self):
        def revoke(*args,**kwargs):
            self.auth=Authority('u','2',frozenset());return {'text':'private'}
        self.read.side_effect=revoke
        with self.assertRaises(PermissionError):self.ask('show my courses and calculate 2+2')
    def test_false_condition(self):
        r=self.ask('if 3 < 2 then calculate 1/0')
        self.assertIn('not executed',r['answer']);self.read.assert_not_called();self.g.run_paid.assert_not_called()
