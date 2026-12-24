import hashlib,json,sys,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from cwic.academic_knowledge_pack_r299 import admit,cache_plan,MAX_CORE,MAX_CACHE
NOW=datetime(2026,12,14,tzinfo=timezone.utc)
class PackTests(unittest.TestCase):
    def setUp(self):
        self.row=dict(id='sample',topic='Example',discipline='Science',summary='Synthetic example only.',revision='one',published_at='2026-12-12T00:00:00Z',attribution='Synthetic reviewer fixture')
        self.grant=dict(approved=True,scope='public_academic',provider='wikipedia',license='CC-BY-SA-4.0',source_url='https://en.wikipedia.org/wiki/Example',license_evidence_url='https://en.wikipedia.org/wiki/Example',reviewed_at='2026-12-13T00:00:00Z',expires_at='2026-12-15T00:00:00Z')
    def call(self,rows=None,**kw):
        raw=json.dumps({'schema':1,'records':rows if rows is not None else [self.row]}).encode();g={**self.grant,'sha256':hashlib.sha256(raw).hexdigest()};g.update(kw);return admit(raw,g,NOW)
    def test_attribution(self):
        r=self.call()[0];self.assertEqual(r['license'],'CC-BY-SA-4.0');self.assertEqual(r['attribution'],self.row['attribution'])
    def test_bad_hash(self):
        with self.assertRaises(ValueError):self.call(sha256='fake')
    def test_unapproved(self):
        with self.assertRaises(ValueError):self.call(approved=False)
    def test_private(self):
        with self.assertRaises(ValueError):self.call(scope='student')
    def test_unlicensed(self):
        with self.assertRaises(ValueError):self.call(license='unknown')
    def test_host_spoof(self):
        for u in ['https://en.wikipedia.org.evil.test/wiki/x','https://evil.test@en.wikipedia.org/wiki/x','https://en.wikipedia.org:443/wiki/x','http://en.wikipedia.org/wiki/x']:
            with self.subTest(u=u),self.assertRaises(ValueError):self.call(source_url=u)
    def test_expired(self):
        with self.assertRaises(ValueError):self.call(expires_at='2026-12-14T00:00:00Z')
    def test_future(self):
        with self.assertRaises(ValueError):self.call(reviewed_at='2026-12-15T00:00:00Z')
    def test_duplicate_id(self):
        with self.assertRaises(ValueError):self.call([self.row,self.row])
    def test_deduplication(self):self.assertEqual(len(self.call([self.row,{**self.row,'id':'b'}])),1)
    def test_conflict(self):
        with self.assertRaises(ValueError):self.call([self.row,{**self.row,'id':'b','summary':'Different claim.'}])
    def test_invalid_fields(self):
        with self.assertRaises(ValueError):self.call([{**self.row,'account':'student'}])
    def test_future_publication(self):
        with self.assertRaises(ValueError):self.call([{**self.row,'published_at':'2026-12-16T00:00:00Z'}])
    def test_size(self):
        with self.assertRaises(ValueError):admit(b'x'*(MAX_CORE+1),{},NOW)
    def test_cache(self):
        p=lambda i,b,day,exp:dict(id=i,bytes=b,scope='public_academic',reviewed_at=f'2026-12-{day}T00:00:00Z',expires_at=f'2026-12-{exp}T00:00:00Z')
        self.assertEqual(cache_plan([p('new',8,13,15),p('old',8,12,15),p('expired',1,10,14)],NOW,budget=10),{'retain':['new'],'evict':['expired','old'],'bytes':8})
    def test_cache_scope(self):
        with self.assertRaises(ValueError):cache_plan([{'scope':'private'}],NOW)
    def test_cache_budget(self):
        with self.assertRaises(ValueError):cache_plan([],NOW,budget=MAX_CACHE+1)
if __name__=='__main__':unittest.main(verbosity=2)
