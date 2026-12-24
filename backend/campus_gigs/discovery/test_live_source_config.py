import json
import unittest
from pathlib import Path
from unittest.mock import patch
from campus_gigs.discovery.collector import collect, board_endpoint

class LiveSourceConfigurationTests(unittest.TestCase):
    def test_configures_real_board_tokens_for_discovery(self):
        conf=json.loads((Path(__file__).parent/'sources.json').read_text())
        self.assertTrue({'moniepoint','canonical','nysonian'}.issubset({s['board'] for s in conf['sources']}))
        self.assertGreaterEqual(len(conf['sources']), 7)
        self.assertGreaterEqual(sum(bool(s['approved_for_discovery']) for s in conf['sources']), 10)
        self.assertFalse(next(s for s in conf['sources'] if s['board']=='canonicaljobs')['approved_for_discovery'])
        self.assertTrue(all(not s['approved_for_reuse'] for s in conf['sources']))

    @patch('campus_gigs.discovery.collector.time.sleep')
    def test_unlicensed_description_removed_and_candidate_not_published(self, _sleep):
        conf={'sources':[{'name':'Employer public board','employer':'Employer','provider':'greenhouse','board':'example','approved_for_discovery':True,'approved_for_reuse':False}]}
        def fake_fetch(url):
            self.assertEqual(url,board_endpoint(conf['sources'][0]))
            return {'jobs':[{'id':42,'title':'Research Intern','absolute_url':'https://job-boards.greenhouse.io/example/jobs/42','content':'Private description','location':{'name':'Remote'}}]}
        result=collect(conf,fetcher=fake_fetch)
        self.assertEqual(result['boards_checked'],1)
        self.assertEqual(len(result['candidates']),1)
        candidate=result['candidates'][0]
        self.assertEqual(candidate['description'],'')
        self.assertEqual(candidate['_screening_description'],'Private description')
        self.assertFalse(candidate['reuse_approved'])
        self.assertTrue(candidate['review_required'])
        self.assertFalse(candidate['paid_confirmed'])
        self.assertFalse(candidate['nigeria_eligible'])
        self.assertFalse(candidate['undergraduate_eligible'])

if __name__=='__main__': unittest.main()
