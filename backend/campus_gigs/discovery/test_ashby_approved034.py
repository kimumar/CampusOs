import unittest
from campus_gigs.discovery.ashby_approved034 import endpoint,normalize,collect_approved

class AshbyReviewOnlyTests(unittest.TestCase):
    def test_only_board_tokens(self):
        with self.assertRaises(ValueError):endpoint('https://evil.com')
        self.assertIn('api.ashbyhq.com',endpoint('someemployer'))
    def test_conservative_candidate(self):
        source={'name':'Example board','employer':'Example','provider':'ashby','board':'example','approved_for_discovery':True}
        payload={'jobs':[{'id':'1','title':'Junior Assistant','jobUrl':'https://jobs.ashbyhq.com/example/1','location':'Remote','descriptionPlain':'Remote job'}]}
        results=collect_approved({'sources':[source]},fetcher=lambda board:payload)
        self.assertEqual(len(results['candidates']),1)
        self.assertTrue(results['candidates'][0]['review_required'])
        self.assertFalse(results['candidates'][0]['nigeria_eligible'])
        self.assertEqual(results['candidates'][0]['description'],'')
    def test_reject_third_party_url(self):
        source={'name':'X','employer':'X'}
        self.assertEqual(normalize(source,{'jobs':[{'id':'1','title':'Intern','jobUrl':'https://evil.example/1'}]}),[])
if __name__=='__main__':unittest.main()
