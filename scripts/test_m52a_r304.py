"""Synthetic reviewed acquisition selection; no transport or runtime."""
import json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'scripts')]
from test_m52a_r300 import fixture,NOW
from cwic.academic_knowledge_r300 import acquisition_plan,grants,grant_key,SOURCE_LIMIT,prepare
class Acquisition(unittest.TestCase):
 def setUp(self):self.g,self.raw=fixture();self.reg=grants(json.dumps([self.g]),NOW)
 def test_exact_selection(self):
  p=acquisition_plan(self.reg,[0],NOW);self.assertEqual(p['grant_sha256'],grant_key(self.g));self.assertEqual(p['source_sha256'],self.g['source_sha256']);self.assertEqual(p['max_source_bytes'],SOURCE_LIMIT);self.assertIn('titles=Example',p['url']);self.assertTrue(prepare(self.raw,self.g,NOW))
 def test_no_private_query_or_batch(self):
  for slots in ([],[0,0],['my lecture note'],[True],[8],[1],0):
   with self.subTest(slots=slots),self.assertRaises(ValueError):acquisition_plan(self.reg,slots,NOW)
 def test_budget(self):
  for size in (0,True,SOURCE_LIMIT-1,SOURCE_LIMIT+1):
   with self.assertRaises(ValueError):acquisition_plan(self.reg,[0],NOW,budget=size)
 def test_revoked_or_expired(self):
  for g in ({**self.g,'approved':False},{**self.g,'expires_at':'2026-12-13T12:00:00Z'},{**self.g,'slot':1}):
   with self.assertRaises(ValueError):acquisition_plan({0:g},[0],NOW)
 def test_manual_provider_no_endpoint(self):
  for provider,url in [('nigeria','https://www.nigerianstat.gov.ng/synthetic'),('openstax','https://openstax.org/synthetic')]:
   g={**self.g,'provider':provider,'format':'reviewed_pack','license':'CC-BY-4.0','source_url':url,'license_evidence_url':url}
   with self.assertRaises(ValueError):acquisition_plan({0:g},[0],NOW)
 def test_wikidata(self):
  g,_=fixture('wikidata');p=acquisition_plan({0:g},[0],NOW);self.assertIn('ids=Q123',p['url'])
 def test_operator_gate_wiring(self):
  s=(ROOT/'backend/cwic/academic_knowledge_store_r300.py').read_text().split('def fetch_reviewed(',1)[1];self.assertLess(s.index("CW_REVIEWED_ACADEMIC_FETCH_R300"),s.index('acquisition_plan(registry'));self.assertLess(s.index('acquisition_plan(registry'),s.index('raw=transport'));self.assertLess(s.index('latest=configured'),s.index('return import_reviewed'))
if __name__=='__main__':unittest.main(verbosity=2)
