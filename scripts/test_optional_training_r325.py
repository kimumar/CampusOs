import ast,sys,unittest,hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.community_training_rules_m48b import MODULES,digest,partnership_guide,grade
from accounts.community_credential_rules_m48b import module_snapshot,module_digest,curriculum_digest,completed_snapshot,recognition_badge,MODULE_RECORD_VERSION,VERSION
from accounts.business_rules_m09 import COMMERCIAL
class OptionalTraining(unittest.TestCase):
 def row(self,module='product',**kw):return dict(module=module,content_sha256=digest(module),last_score=3,completed_at='2026-01-01T00:00:00Z',**kw)
 def test_individual_completion_is_enough(self):
  for m in MODULES:
   row=self.row(m);self.assertEqual(module_snapshot([row],m)[0]['id'],m);self.assertNotEqual(module_digest(m),curriculum_digest());self.assertIsNone(recognition_badge(MODULE_RECORD_VERSION,module_digest(m),module_snapshot([row],m),False))
  with self.assertRaises(ValueError):completed_snapshot([self.row()])
 def test_wrong_stale_incomplete_duplicate_rejected(self):
  row=self.row()
  for records,module in [([], 'product'),([row,row],'product'),([row],'leadership'),([row],'bad'),([dict(row,last_score=2)],'product'),([dict(row,last_score=True)],'product'),([dict(row,completed_at=None)],'product'),([dict(row,content_sha256='0'*64)],'product')]:
   with self.subTest(records=records,module=module),self.assertRaises(ValueError):module_snapshot(records,module)
 def test_distinct_digests_preserve_full_record(self):
  self.assertEqual(len({module_digest(m) for m in MODULES}),5)
  self.assertEqual(recognition_badge(VERSION,curriculum_digest(),completed_snapshot([self.row(m) for m in MODULES]),False),'Owner-reviewed current ambassador training')
 def test_category_coverage_and_witness(self):
  g=partnership_guide();self.assertEqual([i['category'] for i in g['items']],list(COMMERCIAL));self.assertEqual(g['sha256'],hashlib.sha256(json.dumps([g['version'],g['items'],g['policy']],ensure_ascii=False,separators=(',',':')).encode()).hexdigest())
  self.assertIn('UAD02',g['policy']);self.assertIn('LC02',g['policy']);self.assertIn('net proceeds',g['policy']);g['items'][0]['guidance']='corrupt';self.assertNotEqual(g,partnership_guide())
 def test_source_contracts_and_optional_ui(self):
  paths=['community_credential_m48b.py','community_credential_rules_m48b.py','community_training_m48b.py','community_training_rules_m48b.py','appointment_credential_m48b.py','business_views_m09.py','models.py','migrations/0084_optional_training_records.py']
  for path in paths:ast.parse((ROOT/'backend/accounts'/path).read_text())
  c=(ROOT/'backend/accounts/community_credential_m48b.py').read_text();a=(ROOT/'backend/accounts/appointment_credential_m48b.py').read_text();v=(ROOT/'backend/accounts/business_views_m09.py').read_text();w=(ROOT/'backend/accounts/templates/accounts/ambassador_m12.html').read_text();n=(ROOT/'mobile/lib/screens/ambassador_m16_screen.dart').read_text();o=(ROOT/'backend/accounts/templates/accounts/business_m09.html').read_text()
  self.assertIn('financial_write(issue_optional',v);self.assertIn('optional_training_credential_issue',o);self.assertIn('required=False',(ROOT/'backend/accounts/community_training_m48b.py').read_text());self.assertIn('Optional learning',w);self.assertIn('Optional learning',n);self.assertIn('optional_reference',n);self.assertIn('optional_reference',w);self.assertIn('current_appointment(user,binding,lock=True)',c);self.assertIn('curriculum_version=VERSION',a);self.assertIn('module_snapshot(records,module)',c)
  self.assertNotIn('RewardLedger',c);self.assertNotIn('ambassador_until',c)
if __name__=='__main__':unittest.main()
