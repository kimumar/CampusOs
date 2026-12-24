"""Offline reviewed-set partition tests. Synthetic content only."""
import json,sys,unittest,copy
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'));sys.path.insert(0,str(ROOT/'scripts'))
from test_m52a_r300 import fixture,NOW
from cwic.academic_knowledge_r300 import canonical,digest,grant_key,slot_key,STATUS,prepare
from cwic.academic_distribution_r301 import project,partition_payload,MAX_BYTES,MAX_SET_BYTES

def synthetic(slot,count=75,summary='x'*1800):
    g,raw=fixture();r=json.loads(prepare(raw,g,NOW))['records'][0]
    pack=canonical({'schema':1,'records':[{**r,'id':f'x{i}','topic':f'Topic {i}','summary':summary} for i in range(count)]})
    g.update(slot=slot,format='reviewed_pack',sha256=digest(pack),source_sha256=digest(pack))
    row=SimpleNamespace(feed_key=slot_key(slot),grant=grant_key(g),status=STATUS,checked_at=NOW,rows=[{'pack':pack.decode()}])
    return g,row
class Partitions(unittest.TestCase):
    def get(self,*items):return project({i:g for i,(g,_) in enumerate(items)},[r for _,r in items],NOW,expanded=True)
    def test_large_complete(self):
        b=self.get(synthetic(0));p=json.loads(b['payload']);self.assertEqual(p['schema'],2);self.assertGreater(len(b['payload'].encode()),MAX_BYTES);self.assertEqual(sum(len(x['records']) for x in p['partitions']),75);self.assertTrue(all(len(canonical(x))<=MAX_BYTES for x in p['partitions']));self.assertEqual(digest(b['payload'].encode()),b['digest'])
    def test_deterministic_and_conflicts_preserved(self):
        a,b=synthetic(0),synthetic(1,75,'y'*1800);result=self.get(a,b);p=json.loads(result['payload']);rows=[r for x in p['partitions'] for r in x['records']];self.assertEqual(len(rows),150);self.assertEqual(len({r['summary'] for r in rows if r['topic']=='Topic 1'}),2);self.assertEqual(result,project({0:a[0],1:b[0]},[b[1],a[1]],NOW,expanded=True))
    def test_missing_active_pack_withholds(self):
        a,b=synthetic(0),synthetic(1);self.assertEqual(json.loads(project({0:a[0],1:b[0]},[a[1]],NOW,expanded=True)['payload'])['records'],[])
    def test_duplicate_active_snapshot_withholds(self):
        a=synthetic(0);self.assertEqual(json.loads(project({0:a[0]},[a[1],a[1]],NOW,expanded=True)['payload'])['records'],[])
    def test_exact_duplicate_only_dedup(self):
        a,b=synthetic(0),synthetic(1);p=json.loads(self.get(a,b)['payload']);self.assertEqual(sum(len(x['records']) for x in p['partitions']),75)
    def test_global_budget_no_truncation(self):
        self.assertIsNone(partition_payload([{'topic':str(i),'summary':'x'*2000} for i in range(500)]))
        self.assertIsNone(partition_payload([{'summary':'x'*MAX_BYTES}]))
    def test_row_budget(self):self.assertIsNone(partition_payload([{'id':i} for i in range(2049)]))
    def test_live_snapshot_uses_expanded(self):
        self.assertIn('now,expanded=True)',(ROOT/'backend/cwic/academic_distribution_r301.py').read_text())
if __name__=='__main__':unittest.main(verbosity=2)
