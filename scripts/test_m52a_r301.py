import copy,json,sys,unittest
from types import SimpleNamespace
from pathlib import Path
from datetime import timedelta
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'));sys.path.insert(0,str(ROOT/'scripts'))
from test_m52a_r300 import fixture,NOW
from cwic.academic_knowledge_r300 import prepare,grant_key,slot_key,STATUS,digest,canonical
from cwic.academic_distribution_r301 import project,MAX_BYTES

class Distribution(unittest.TestCase):
    def setUp(self):
        self.g,self.raw=fixture();self.pack=prepare(self.raw,self.g,NOW);self.row=SimpleNamespace(feed_key=slot_key(0),grant=grant_key(self.g),status=STATUS,checked_at=NOW,rows=[{'pack':self.pack.decode()}])
    def bundle(self,rows=None,active=None,now=NOW):return project({0:self.g} if active is None else active,[self.row] if rows is None else rows,now)
    def records(self,b):return json.loads(b['payload'])['records']
    def test_exact_integrity(self):
        b=self.bundle();self.assertEqual(b['digest'],digest(b['payload'].encode()));self.assertEqual(len(self.records(b)),1);self.assertEqual(b['expires_at'],int((NOW+timedelta(minutes=15)).timestamp()))
    def test_no_approval(self):self.assertEqual(self.records(self.bundle(active={})),[])
    def test_missing_slot(self):self.assertEqual(self.records(self.bundle(rows=[])),[])
    def test_corrupt_pack(self):
        self.row.rows[0]['pack']+=' ';self.assertEqual(self.records(self.bundle()),[])
    def test_grant_revoked(self):
        self.row.grant='revoked';self.assertEqual(self.records(self.bundle()),[])
    def test_expiry(self):self.assertEqual(self.records(self.bundle(now=NOW+timedelta(days=2))),[])
    def test_missing_second_slot_not_partial(self):
        second={**self.g,'slot':1};self.assertEqual(self.records(self.bundle(active={0:self.g,1:second})),[])
    def test_wrong_namespace(self):
        self.row.status='other';self.assertEqual(self.records(self.bundle()),[])
    def test_future_snapshot(self):
        self.row.checked_at=NOW+timedelta(seconds=1);self.assertEqual(self.records(self.bundle()),[])
    def test_large_set_no_partial(self):
        g={**self.g,'format':'reviewed_pack'};r=json.loads(self.pack)['records'][0];pack=canonical({'schema':1,'records':[{**r,'id':f'x{i}','topic':f'Topic {i}','summary':'a'*2000} for i in range(70)]});g['sha256']=digest(pack);g['source_sha256']=digest(pack);self.row.grant=grant_key(g);self.row.rows=[{'pack':pack.decode()}];self.assertGreater(len(pack),MAX_BYTES);self.assertEqual(self.records(self.bundle(active={0:g})),[])
    def test_wiring(self):
        for file in ['backend/cwic/chat_api_r161.py','backend/accounts/chat_web_r161.py']:self.assertIn('knowledge_delivery(request.user,authorize',(ROOT/file).read_text())
        s=(ROOT/'backend/cwic/chat_service_r161.py').read_text();p=s[s.index('def local_turn'):s.index('def turn')];self.assertLess(p.index('if not current_knowledge()'),p.index('usage=reserve'));self.assertIn('publication.bind(current_knowledge)',p);self.assertEqual(p.count('usage=reserve('),1)
    def test_client_wiring(self):
        s=(ROOT/'mobile/lib/screens/campus_ai_r161.dart').read_text();self.assertIn('ReviewedKnowledgeR301.lookup(q,knowledgeGuard,previous:last)',s);self.assertIn('spendCoreOffline',s);self.assertIn("'knowledge_digest':reviewed.digest",s);self.assertIn('reviewed.expires>ReviewedKnowledgeR301.now()',s)
        s=(ROOT/'backend/accounts/static/accounts/chat_ui_r161.js').read_text();self.assertIn('reviewedApi.refresh',s);self.assertIn('reviewedApi.select(q,cached.rows,c.turns.at(-1))',s);self.assertIn('knowledge_digest:reviewed.digest',s)
if __name__=='__main__':unittest.main(verbosity=2)
