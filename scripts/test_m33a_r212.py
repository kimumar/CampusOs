"""Shared M33A vectors, routing and bounded consumer regression."""
import json,math,unittest
from pathlib import Path
from cwic.academic_compute_r188 import question_algebra_extension,algebra_message
from cwic.chat_router_r161 import route
ROOT=Path(__file__).resolve().parents[1]
VECTORS=json.loads((ROOT/'scripts/fixtures/academic_algebra_r212.json').read_text())
class AlgebraContract(unittest.TestCase):
    def compare(self,actual,expected):
        if isinstance(expected,list):
            self.assertEqual(len(actual),len(expected))
            for a,e in zip(actual,expected):self.compare(a,e)
        else:self.assertTrue(math.isclose(actual,expected,rel_tol=1e-12,abs_tol=1e-13),(actual,expected))
    def test_vectors(self):
        for row in VECTORS:
            with self.subTest(q=row['q']):
                result=question_algebra_extension(row['q'])
                if row['status'] is None:self.assertIsNone(result);continue
                self.assertEqual(result['status'],row['status'])
                if row['status']=='ok':
                    self.assertEqual(result['kind'],row['kind']);key='values' if 'values' in row else 'value';self.compare(result[key],row[key]);self.assertIn('Approximate result',algebra_message(result))
    def test_route_no_inference(self):
        for row in VECTORS:
            if row['status'] is None or len(row['q'])>300:continue
            with self.subTest(q=row['q']):
                r=route(row['q']);self.assertFalse(r.get('academic_generation'));self.assertNotIn('tool',r);self.assertEqual(r['text'],algebra_message(question_algebra_extension(row['q'])))
    def test_private_and_concept_routes_preserved(self):
        self.assertEqual(route('Show my courses')['tool'],'academic.courses.read');self.assertTrue(route('Explain photosynthesis').get('academic_generation'))
    def test_no_new_client_authority_or_model_calls(self):
        js=(ROOT/'backend/accounts/static/accounts/academic_numeric_r211.js').read_text();dart=(ROOT/'mobile/lib/services/academic_numeric_r211.dart').read_text()
        self.assertNotIn('fetch(',js);self.assertNotIn('eval(',js);self.assertNotIn('AuthApi',dart);self.assertNotIn('http.',dart)
        self.assertIn('AcademicNumericR211.answer(question,plus:plus)',(ROOT/'mobile/lib/services/academic_assistant_r90.dart').read_text());self.assertIn('await window.cwCheckStudyAccessR155();guard(n)',(ROOT/'backend/accounts/static/accounts/chat_ui_r161.js').read_text())
