"""General lesson output checks with the actual existing scalar library; no inference."""
import json
import unittest
from cwic.tutor_rules_r181 import validated_response, verify_lesson_equalities, TUTOR_CONTRACT_REVISION

class LessonVerification(unittest.TestCase):
    def raw(self, data):
        return {'done':True,'done_reason':'stop','response':json.dumps(data,ensure_ascii=False)}
    def validate(self, data, mode='explain'):
        return validated_response(self.raw(data),mode,plus=True,question='Explain arithmetic')
    def test_supported_equalities(self):
        for line in ['2+2=4','**2×3 = 6**','- 10 ÷ 2 = 5','1. 2^3 = 8','`2+2=4`','1e-3 = 0.001','2+2=2*2','−2 × −3 = 6','0.1+0.2=0.3']:
            with self.subTest(line=line):
                self.assertEqual(verify_lesson_equalities(line),1)
                self.assertEqual(self.validate({'answer':line})['answer'],line)
    def test_false_or_undefined_is_never_published(self):
        for line in ['**2×3 = 7**','- 10 ÷ 2 = 6','1. 2^3 = 9','`2+2=5`','1e-3 = 0.01','2+2=2*3','0=1e-10','1e309=0','1/0=0','2+2=4\n**3*3=8**']:
            with self.subTest(line=line):
                with self.assertRaises(ValueError):self.validate({'answer':line})
                with self.assertRaises(ValueError):self.validate({'answer':'An example.','example':line})
                with self.assertRaises(ValueError):self.validate({'answer':'An assumption.','assumptions':line})
        with self.assertRaises(ValueError):self.validate({'mode':'explain','content':{'answer':'2+2=5'}},mode='auto')
    def test_bounds_and_unverified_non_scalar_text(self):
        self.assertEqual(verify_lesson_equalities('x=5','2+2=5 units','A source says this.'),0)
        self.assertEqual(self.validate({'answer':'x=5'})['answer'],'x=5')
        with self.assertRaises(ValueError):verify_lesson_equalities('2+2=4\n'*13)
        self.assertEqual(verify_lesson_equalities('2+2=4\n'*12),12)
        self.assertEqual(TUTOR_CONTRACT_REVISION,'r340-scalar-equality-validation-1')

if __name__=='__main__':unittest.main()
