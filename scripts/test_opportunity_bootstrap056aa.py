import sys,unittest,json
from pathlib import Path
from datetime import timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from cwic.opportunity_bootstrap056aa import REVIEWED,fresh_records,direct_seed_candidate,DECLARATIONS
from cwic.autonomous_source_rules056 import grants
class TestBootstrap(unittest.TestCase):
    def test_freshness(self):
        self.assertEqual(len(fresh_records(REVIEWED)),4)
        self.assertEqual(len(fresh_records(REVIEWED+timedelta(days=4))),3)
        self.assertEqual(fresh_records(REVIEWED+timedelta(days=7)),[])
    def test_scoped_policy(self):
        p=grants(json.dumps(DECLARATIONS),REVIEWED)
        self.assertEqual(len(p),1);self.assertEqual(len(p[0]['seeds']),3)
    def test_direct_page(self):
        u='https://erc.europa.eu/apply-grant/starting-grant'
        self.assertEqual(direct_seed_candidate(b'<h1>Starting Grant</h1>',u)[0]['source_url'],u)
        self.assertEqual(direct_seed_candidate(b'<h1>About us</h1>',u),[])
        self.assertEqual(direct_seed_candidate(b'<h1>Starting Grant</h1>','https://other.example'),[])
if __name__=='__main__':unittest.main()
