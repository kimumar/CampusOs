"""Offline partition protocol and complete-set checks; synthetic fixtures only."""
import json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'));sys.path.insert(0,str(ROOT/'scripts'))
from test_m52a_r302 import synthetic,NOW
from cwic.academic_distribution_r301 import project,partition_response,MAX_BYTES
from cwic.academic_knowledge_r300 import digest,canonical
class Delta(unittest.TestCase):
    def setUp(self):
        g,row=synthetic(0);self.b={**project({0:g},[row],NOW,expanded=True),'account':'a','epoch':'e','paid':False,'certificate':None}
    def test_manifest_exact_reconstruction(self):
        m=partition_response(self.b,manifest=True);self.assertIsNone(m['payload']);parts=[]
        for d in m['partition_manifest']:
            p=partition_response(self.b,part=str(d['index']),set_digest=m['digest']);raw=p['fragment'].encode();self.assertEqual(digest(raw),d['digest']);self.assertEqual(len(raw),d['bytes']);self.assertLessEqual(len(raw),MAX_BYTES);parts.append(raw)
        self.assertEqual(b'{"partitions":['+b','.join(parts)+b'],"schema":2}',self.b['payload'].encode())
    def test_stale_and_invalid_indices(self):
        for i,h in [('0','0'*64),('-1',self.b['digest']),('01',self.b['digest']),('16',self.b['digest']),('0',None)]:
            with self.subTest(i=i,h=h),self.assertRaises(PermissionError):partition_response(self.b,part=i,set_digest=h)
    def test_conflicting_options(self):
        with self.assertRaises(ValueError):partition_response(self.b,manifest=True,part='0')
        with self.assertRaises(ValueError):partition_response(self.b,manifest=True,set_digest=self.b['digest'])
    def test_digest_only_unchanged(self):
        b={**self.b,'payload':None};self.assertEqual(partition_response(b,manifest=True),b)
    def test_legacy_unchanged(self):
        raw=canonical({'schema':1,'records':[]});b={**self.b,'payload':raw.decode(),'digest':digest(raw)};self.assertEqual(partition_response(b,manifest=True),b)
        with self.assertRaises(PermissionError):partition_response(b,part='0',set_digest=b['digest'])
    def test_part_account_and_tier_bound(self):
        p=partition_response(self.b,part='0',set_digest=self.b['digest']);self.assertEqual((p['account'],p['epoch'],p['paid']),('a','e',False));self.assertNotIn('certificate',p);self.assertNotIn('payload',p)
    def test_consumers_connected(self):
        self.assertIn('partition_response(bundle',(ROOT/'backend/accounts/chat_web_r161.py').read_text());self.assertIn('fetchPart:async',(ROOT/'backend/accounts/static/accounts/chat_ui_r161.js').read_text());self.assertIn('bundle=snapshot(now)',(ROOT/'backend/cwic/academic_knowledge_store_r300.py').read_text())
if __name__=='__main__':unittest.main(verbosity=2)
