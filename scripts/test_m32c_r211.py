"""Portable M32C conformance: NumExpr is still the existing server calculator."""
import json, math, unittest
from pathlib import Path
from cwic.academic_compute_r188 import question_scalar_extension, question_expression, evaluate_compiled, ComputeError, _SCALAR_UNITS
from cwic.chat_router_r161 import route
ROOT=Path(__file__).resolve().parents[1]
VECTORS=json.loads((ROOT/'scripts/fixtures/academic_numeric_r211.json').read_text())

class LocalScalarContract(unittest.TestCase):
    def test_extension_vectors_and_no_generation(self):
        for row in VECTORS:
            if not row.get('extension'):continue
            with self.subTest(q=row['q']):
                result=question_scalar_extension(row['q']);self.assertEqual(result['status'],row['status'])
                if row['status']=='ok':
                    self.assertTrue(math.isclose(result['value'],row['value'],rel_tol=1e-12,abs_tol=1e-12))
                    self.assertEqual(result.get('unit'),row.get('unit'))
                routed=route(row['q']);self.assertFalse(routed.get('academic_generation',False));self.assertNotIn('tool',routed)
                self.assertIn({'ok':'Approximate result','compatible':'Dimensions are compatible','incompatible':'Dimensions are incompatible','unsupported':'No result is assumed'}[row['status']],routed['text'])
    def test_server_arithmetic_common_vectors(self):
        for row in VECTORS:
            if row.get('extension') or row['status']!='ok':continue
            with self.subTest(q=row['q']):
                expr=question_expression(row['q']);self.assertIsNotNone(expr)
                self.assertTrue(math.isclose(float(evaluate_compiled(expr)),row['value'],rel_tol=1e-12,abs_tol=1e-12))
                self.assertFalse(route(row['q']).get('academic_generation',False))
    def test_no_context_or_private_action_from_extended_numeric(self):
        self.assertIsNone(question_scalar_extension('Show my courses'))
        self.assertEqual(route('Show my courses')['tool'],'academic.courses.read')
        self.assertIsNone(question_scalar_extension('Explain photosynthesis'))
        self.assertTrue(route('Explain photosynthesis').get('academic_generation'))
    def test_numeric_binding_restrictions(self):
        for q in ['calculate pi where pi=2','calculate x where x=1e999','calculate x where x=2, y=3, z=4, a=1, b=1, c=1, d=1, e1=1, f=1','calculate x.__class__ where x=2','calculate x/0 where x=1','convert 1 m^12345678901234567890 to m']:
            with self.subTest(q=q):self.assertEqual(question_scalar_extension(q)['status'],'unsupported')
    def test_unit_table_matches_client_sources(self):
        import re
        for p in ['backend/accounts/static/accounts/academic_numeric_r211.js','mobile/lib/services/academic_numeric_r211.dart']:
            text=(ROOT/p).read_text()
            rows={m[1]:tuple(float(n) for n in m[2].split(',')) for m in re.finditer(r"(?:\b|')([A-Za-z]+)'?:\[([.0-9,\-]+)\]",text) if m[1] in _SCALAR_UNITS}
            self.assertEqual(rows,_SCALAR_UNITS,p)
    def test_client_wiring_is_local_and_gated(self):
        js=(ROOT/'backend/accounts/static/accounts/chat_ui_r161.js').read_text();dart=(ROOT/'mobile/lib/services/academic_assistant_r90.dart').read_text()
        self.assertIn('AcademicNumericR211.answer(question,plus:plus)',dart)
        self.assertIn("await window.cwCheckStudyAccessR155();guard(n)",js)
        self.assertIn('clearNumeric();',js[js.index('function lock(){'):js.index('function clearVisual(){')])
        self.assertIn('window.CWAcademicNumericR211.answer(q,{plus:navigator.onLine&&paid})',js)
        self.assertNotIn('eval(', (ROOT/'backend/accounts/static/accounts/academic_numeric_r211.js').read_text())

if __name__=='__main__':unittest.main()
