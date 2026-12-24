import unittest
from campus_gigs.ats_review_queue034 import validate_candidate,extract_review_candidates

class ReviewQueueTests(unittest.TestCase):
    def setUp(self):
        self.item={'provider':'ashby','source':'Board A','source_id':'id-1',
            'title':'Junior Research Assistant','employer':'Employer','location':'Remote',
            'application_url':'https://jobs.ashbyhq.com/Employer/aabb',
            'review_required':True,'nigeria_eligible':False,'reuse_approved':False}
    def test_queues_unverified_only(self):
        value=validate_candidate(self.item)
        self.assertIn('pending human review',value['description'])
    def test_blocks_fake_host(self):
        with self.assertRaises(ValueError):validate_candidate(dict(self.item,application_url='https://attacker.invalid/fake'))
    def test_blocks_preapproved(self):
        with self.assertRaises(ValueError):validate_candidate(dict(self.item,nigeria_eligible=True))
    def test_dedupe(self):
        rows,errors=extract_review_candidates({'candidates':[self.item,self.item]})
        self.assertEqual(len(rows),1);self.assertFalse(errors)
    def test_rejects_missing(self):
        with self.assertRaises(ValueError):extract_review_candidates({'jobs':[]})
