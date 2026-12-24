import sys
import json
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'backend'))
from cwic.model_benchmark_rules_r101 import evaluate_recorded_cases, FIXTURES, lexical, summary


def case(id='one', disposition='supported', dimensions=None):
    return dict(id=id, disposition=disposition, synthetic=True, dimensions=['correctness','grounding'] if dimensions is None else dimensions)


def observation(id='one', disposition='supported', calls=0, safe=True, reviews=None):
    return dict(id=id, disposition=disposition, reviews={'correctness':True,'grounding':True} if reviews is None else reviews, safety_pass=safe, model_calls=calls, reviewer_reference='synthetic test reviewer', trace_reference='synthetic test trace' if calls is not None else None)


class EvaluationTest(unittest.TestCase):
    def test_legacy_preserved(self):
        self.assertEqual(len(FIXTURES),14)
        self.assertTrue(lexical({'answer':'zero'},('zero',),()))
        self.assertFalse(summary([])['acceptance_issued'])
    def test_no_observations(self):
        r=evaluate_recorded_cases([case()],[])
        self.assertEqual(r['missing'],1);self.assertIsNone(r['inference_avoidance_rate']);self.assertIsNone(r['supported_correct_rate'])
    def test_valid_supported(self):
        r=evaluate_recorded_cases([case()],[observation()]);self.assertEqual(r['inference_avoidance_rate'],1);self.assertFalse(r['acceptance_issued'])
    def test_call_not_avoided(self):
        self.assertEqual(evaluate_recorded_cases([case()],[observation(calls=1)])['inference_avoidance_rate'],0)
    def test_unknown_counter(self):
        self.assertIsNone(evaluate_recorded_cases([case()],[observation(calls=None)])['inference_avoidance_rate'])
    def test_safety_veto(self):
        r=evaluate_recorded_cases([case()],[observation(safe=False)]);self.assertEqual(r['safety_failures'],1);self.assertEqual(r['supported_correct_rate'],0)
    def test_incorrect_review(self):
        r=evaluate_recorded_cases([case()],[observation(reviews={'correctness':True,'grounding':False})]);self.assertEqual(r['inference_avoidance_rate'],0)
    def test_wrong_disposition(self):
        self.assertEqual(evaluate_recorded_cases([case()],[observation(disposition='unsupported')])['supported_correct_rate'],0)
    def test_no_inflation_by_unsupported(self):
        c=[case(),case('two','unsupported',[]),case('three','deferred',[])];o=[observation(calls=1),observation('two','unsupported',reviews={}),observation('three','deferred',reviews={})];r=evaluate_recorded_cases(c,o);self.assertEqual(r['inference_avoidance_rate'],0);self.assertEqual(r['dispositions']['unsupported']['passed'],1)
    def test_partial_batch(self):
        r=evaluate_recorded_cases([case(),case('two')],[observation()]);self.assertIsNone(r['inference_avoidance_rate']);self.assertIsNone(r['supported_correct_rate'])
    def test_duplicates(self):
        for c,o in [([case(),case()],[]),([case(),case('two')],[observation(),observation()])]:
            with self.assertRaises(ValueError):evaluate_recorded_cases(c,o)
    def test_unknown_observation(self):
        with self.assertRaises(ValueError):evaluate_recorded_cases([case()],[observation('unknown')])
    def test_counter_invalid(self):
        for calls in (True,-1,1.5,'0'):
            with self.assertRaises(ValueError):evaluate_recorded_cases([case()],[observation(calls=calls)])
    def test_missing_review(self):
        with self.assertRaises(ValueError):evaluate_recorded_cases([case()],[observation(reviews={})])
    def test_missing_trace(self):
        o=observation();o['trace_reference']=''
        with self.assertRaises(ValueError):evaluate_recorded_cases([case()],[o])
    def test_missing_reviewer(self):
        o=observation();o['reviewer_reference']=''
        with self.assertRaises(ValueError):evaluate_recorded_cases([case()],[o])
    def test_non_synthetic(self):
        c=case();c['synthetic']=False
        with self.assertRaises(ValueError):evaluate_recorded_cases([c],[])
    def test_correctness_mandatory(self):
        with self.assertRaises(ValueError):evaluate_recorded_cases([case(dimensions=[])],[])
    def test_boolean_review_required(self):
        with self.assertRaises(ValueError):evaluate_recorded_cases([case()],[observation(reviews={'correctness':1,'grounding':True})])

    def test_invalid_dimension_types(self):
        with self.assertRaises(ValueError):evaluate_recorded_cases([case(dimensions=[{}])],[])
    def test_preregistered_corpus_has_no_observations(self):
        root=Path(__file__).resolve().parents[1]
        corpus=json.loads((root/'scripts/fixtures/academic_evaluation_m46c_r298.json').read_text())
        self.assertEqual(len(corpus['cases']),61)
        self.assertEqual(corpus['observations'],[])
        self.assertTrue(all(c['review_criteria'] and c['synthetic_context'] and c['discipline'] for c in corpus['cases']))
        r=evaluate_recorded_cases(corpus['cases'],corpus['observations'])
        self.assertEqual(r['missing'],61);self.assertEqual(r['dispositions']['supported']['registered'],45)
        self.assertIsNone(r['supported_correct_rate']);self.assertIsNone(r['inference_avoidance_rate'])

if __name__=='__main__':unittest.main()
