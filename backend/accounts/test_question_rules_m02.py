import unittest
from .question_rules_m02 import validate_question, validate_answers

class QuestionRules(unittest.TestCase):
    def item(self):
        return dict(topic='Topic',question='Question?',options=['A','B','C','D'],correct_index=0,explanation='Explanation',source='Authorized source',permission_confirmed=True,permission_evidence_sha256='a'*64,permission_note='Reviewed evidence location')
    def test_valid(self):self.assertEqual(validate_question(self.item())['correct_index'],0)
    def test_permission_required(self):
        with self.assertRaises(ValueError):validate_question(dict(self.item(),permission_confirmed=False))
    def test_hash_required(self):
        with self.assertRaises(ValueError):validate_question(dict(self.item(),permission_evidence_sha256='unverified'))
    def test_distinct_options(self):
        with self.assertRaises(ValueError):validate_question(dict(self.item(),options=['A','a','C','D']))
    def test_boolean_answer_rejected(self):
        with self.assertRaises(ValueError):validate_question(dict(self.item(),correct_index=True))
    def test_explanation_required(self):
        with self.assertRaises(ValueError):validate_question(dict(self.item(),explanation=''))
    def test_answer_map(self):self.assertEqual(validate_answers([1,2],{'1':0}),([1,2],{'1':0}))
    def test_duplicate_and_unknown(self):
        for ids,answers in [([1,1],{}),([1],{'2':0}),([True],{}),([1],{'1':True}),([1],{'1':4})]:
            with self.subTest(ids=ids,answers=answers),self.assertRaises(ValueError):validate_answers(ids,answers)
