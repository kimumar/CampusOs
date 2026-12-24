import unittest
from .student_rules056 import catalogue_review,circle_reason
from .notice_rules055c import suggest

class StudentRules056(unittest.TestCase):
    def test_removals_and_explicit_inactive(self):
        rows=[{'tool_id':'a','active':True},{'tool_id':'b','active':False}]
        removed,digest=catalogue_review(rows,['a','b','c'])
        self.assertEqual(removed,['b','c'])
        self.assertEqual(catalogue_review(list(reversed(rows)),['c','b','a'])[1],digest)
        self.assertNotEqual(catalogue_review(rows,['a','b'])[1],digest)
        self.assertNotEqual(catalogue_review([{'tool_id':'a','active':True,'name':'Changed'},rows[1]],['a','b','c'])[1],digest)
    def test_no_removal(self):
        self.assertEqual(catalogue_review([{'tool_id':'a','active':True}],['a'])[0],[])
    def test_recommendation_reason(self):
        self.assertEqual(circle_reason(1,2,1,2),'Same department · Your university')
        self.assertEqual(circle_reason(3,None,1,2),'Approved compatible department · Cross-university')
    def test_correction_is_review_only(self):
        for text in ('Cancellation: exam','Correction: deadline','Assignment rescheduled'):
            hints=suggest(text,'Due: 2026-12-10 10:00 WAT')
            self.assertTrue(hints['review_only']);self.assertIsNone(hints['suggested_deadline'])
        self.assertFalse(suggest('Assignment','Due: 2026-12-10 10:00 WAT')['review_only'])
