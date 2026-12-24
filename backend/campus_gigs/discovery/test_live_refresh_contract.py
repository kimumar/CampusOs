"""Offline tests for the public-API candidate filtering contract."""
import unittest
from campus_gigs.discovery.collector import collect

class RefreshContractTests(unittest.TestCase):
    def test_live_candidate_cannot_be_autopublished(self):
        config = {'sources': [{'name':'Example careers','employer':'Example','provider':'greenhouse',
                               'board':'example','approved_for_discovery':True,'approved_for_reuse':False}]}
        def fake_fetch(url):
            return {'jobs':[{'id':123, 'title':'Research Assistant','absolute_url':'https://jobs.example.org/123',
                             'location':{'name':'Nigeria'},'content':'Salary paid monthly'}]}
        result = collect(config, fetcher=fake_fetch)
        self.assertEqual(len(result['candidates']),1)
        job=result['candidates'][0]
        self.assertFalse(job['paid_confirmed'])
        self.assertFalse(job['nigeria_eligible'])
        self.assertFalse(job['undergraduate_eligible'])
        self.assertTrue(job['review_required'])
        self.assertFalse(job['reuse_approved'])
        self.assertEqual(job['description'], '')
        self.assertEqual(job['_screening_description'], 'Salary paid monthly')

    def test_unapproved_source_not_fetched(self):
        result=collect({'sources':[{'name':'Closed','employer':'X','provider':'greenhouse',
                                   'board':'closed','approved_for_discovery':False}]},
                       fetcher=lambda url: self.fail('Must not fetch'))
        self.assertEqual(result['boards_checked'],0)

if __name__=='__main__':
    unittest.main()
