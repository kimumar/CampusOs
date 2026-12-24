import sys,unittest,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from accounts.community_training_rules_m48b import MODULES,VERSION,digest
from accounts.community_credential_rules_m48b import recognition_badge,curriculum_digest,completed_snapshot
class RecognitionTests(unittest.TestCase):
    def setUp(self):
        self.rows=completed_snapshot([{'module':m,'content_sha256':digest(m),'last_score':3,'completed_at':'2026-01-01T00:00:00Z'} for m in MODULES]);self.bundle=curriculum_digest()
    def test_owner_issued_snapshot(self):self.assertEqual(recognition_badge(VERSION,self.bundle,self.rows,False),'Owner-reviewed current ambassador training')
    def test_revoked(self):self.assertIsNone(recognition_badge(VERSION,self.bundle,self.rows,True))
    def test_obsolete_version(self):self.assertIsNone(recognition_badge('old',self.bundle,self.rows,False))
    def test_bad_digest(self):self.assertIsNone(recognition_badge(VERSION,'a'*64,self.rows,False))
    def test_missing_module(self):self.assertIsNone(recognition_badge(VERSION,self.bundle,self.rows[:-1],False))
    def test_duplicate(self):self.assertIsNone(recognition_badge(VERSION,self.bundle,self.rows[:-1]+self.rows[:1],False))
    def test_altered_snapshot(self):
        for k,v in [('title','forged'),('completed_at',''),('content_sha256','a'*64),('id',[]),('unexpected',True)]:
            with self.subTest(key=k):
                rows=copy.deepcopy(self.rows);rows[0][k]=v;self.assertIsNone(recognition_badge(VERSION,self.bundle,rows,False))
    def test_unknown_revoked(self):self.assertIsNone(recognition_badge(VERSION,self.bundle,self.rows,None))
class ProfessionalTests(unittest.TestCase):
    def setUp(self):
        from accounts.community_ambassador_rules_m48a import professional_routes
        self.routes=professional_routes
    def test_free(self):
        self.assertEqual(self.routes({'features':{'account':True,'cv':True,'circles':True}}),{'cv':True,'gigs':False,'opportunities':False,'circles':True})
    def test_plus_and_switches(self):
        state={'features':dict.fromkeys(('account','cv','gigs','opportunities','circles'),True),'remote_disabled_features':['gigs','circles']}
        self.assertEqual(self.routes(state),{'cv':True,'gigs':False,'opportunities':True,'circles':False})
    def test_no_account(self):
        self.assertFalse(any(self.routes({'features':{'account':False,'cv':True,'gigs':True}}).values()))
    def test_maintenance(self):
        self.assertFalse(any(self.routes({'features':dict.fromkeys(('account','cv','gigs','opportunities','circles'),True),'maintenance_mode':True}).values()))
if __name__=='__main__':unittest.main()
