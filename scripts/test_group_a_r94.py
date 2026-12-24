import sys, unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from accounts.provider_credit_rules_r94 import valid_policy, window, CAPS

class GroupAR94(unittest.TestCase):
    def test_limits(self):
        for provider,(daily,monthly) in CAPS.items():
            self.assertTrue(valid_policy(provider,daily,monthly,'zero charge evidence',True))
            for d,m in [(0,monthly),(daily+1,monthly),(daily,monthly+1),(True,monthly),(daily,0)]:
                self.assertFalse(valid_policy(provider,d,m,'zero charge evidence',True))
        self.assertFalse(valid_policy('unknown',1,1,'zero charge evidence',True))
    def test_no_unknown_cost(self):
        for proof,zero in [('',True),('zero charge evidence',False),('zero charge evidence',1),(None,True)]:
            self.assertFalse(valid_policy('tavily',1,2,proof,zero))
    def test_utc_window(self):
        now=datetime(2027,1,1,0,30,tzinfo=timezone(timedelta(hours=1)))
        month,day=window(now)
        self.assertEqual(str(month),'2026-12-01');self.assertEqual(str(day),'2026-12-31')
        with self.assertRaises(ValueError):window(datetime(2027,1,1))
    def test_transport_wiring(self):
        for filename, gate, network in [('search038.py','reserve(provider)','with build_opener'),('discover_boards035.py','reserve("brave")','with build_opener'),('discovery_jooble.py','reserve("jooble")','with build_opener'),('careerjet044.py','reserve("careerjet")','with build_opener'),('safety036.py',"reserve('himalayas')","headers['Authorization']='Bearer '+key")]:
            text=(ROOT/'backend/campus_gigs'/filename).read_text()
            self.assertLess(text.index(gate),text.index(network))
    def test_mobile_scope(self):
        auth=(ROOT/'mobile/lib/services/auth_api.dart').read_text()
        main=(ROOT/'mobile/lib/main.dart').read_text()
        notice=(ROOT/'mobile/lib/core/release_notice_r18.dart').read_text()
        sync=(ROOT/'mobile/lib/services/cloud_sync.dart').read_text()
        self.assertIn('releaseStatus(advisory: true)',notice)
        self.assertIn('AuthApi.releaseStatus()',main)
        self.assertIn('_policyRevisionEpoch == epoch && _policyRevisionAccount == id',auth)
        self.assertNotIn('_lastFullProgress',sync)
        self.assertIn('await ProgressDeltaR96.sync(owner,generation)',sync)
        delta=(ROOT/'mobile/lib/services/progress_delta_r96.dart').read_text()
        self.assertIn('await AuthApi.progressWriteR96(batch);\n      check();',delta);self.assertIn('void check(){\n      _scope(owner,epoch);',delta)
