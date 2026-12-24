"""Portable R182 contracts: synthetic artifacts only, no live model or Django."""
import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from cwic.optional_shared_rules_r182 import released_seconds
from cwic.class_rules_r182 import token_digest,join_allowed
from cwic.model_stage_r182 import stage
from accounts.supervision_rules_r179 import optional_plan

class SharedBudget(unittest.TestCase):
 def test_free_support_and_owner_share_residual(self):
  used={'paid_academic':600,'free_promo':40,'career_discovery':100}
  self.assertEqual(released_seconds(1000,used,740),0)
  self.assertEqual(released_seconds(1000,used,990),0)
  used['free_promo']=100;self.assertEqual(released_seconds(1000,used,800),0)
 def test_corruption(self):
  for used,master in [({},1),({'paid_academic':1,'free_promo':20,'career_discovery':3},12),({'paid_academic':1,'free_promo':-1,'career_discovery':3},5)]:
   with self.assertRaises(ValueError):released_seconds(1000,used,master)
 def test_paid_priority(self):
  base=dict(accepted=True,enabled=True,budget='within',resource_ok=True,measured=1000,master=700,free_used=30,queue=0,busy=False,paid_quiet=True,amount=40,free=True,limit=100,used=0,verified_released=70)
  self.assertTrue(optional_plan(**base))
  for changed in ({'queue':1},{'paid_quiet':False},{'budget':'critical'},{'verified_released':39},{'accepted':False},{'free_used':70}):self.assertFalse(optional_plan(**(base|changed)))
class ClassContract(unittest.TestCase):
 def test_token_digest_and_invalid(self):
  token='a'*43;self.assertEqual(token_digest(token),hashlib.sha256(token.encode()).hexdigest())
  for bad in ('a'*42,'a'*44,'../'+'a'*40,'a'*42+'\n',None):
   with self.assertRaises(ValueError):token_digest(bad)
 def test_join_explicit_and_idempotent(self):
  self.assertTrue(join_allowed(None,(1,'100'),True));self.assertFalse(join_allowed((1,'100'),(1,'100'),True))
  for existing,confirmed in ((None,False),((2,'100'),True),((1,'200'),True),(None,1)):
   with self.assertRaises(ValueError):join_allowed(existing,(1,'100'),confirmed)
class Stage(unittest.TestCase):
 def test_isolated_copy_and_no_activation(self):
  from cwic.model_identity_r180 import MANIFEST
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);src=root/'src';src.mkdir();m=src/MANIFEST;m.parent.mkdir(parents=True);m.write_text('synthetic manifest');blob=src/'blobs'/('sha256-'+'a'*64);blob.parent.mkdir();blob.write_bytes(b'synthetic blob')
   exe=root/'runtime';exe.write_bytes(b'fake-runtime-not-executed');runtime=hashlib.sha256(exe.read_bytes()).hexdigest()
   receipt={'total_bytes':14,'blobs':[{'sha256':'a'*64}], 'activation':False}
   def check(p,expected):
    self.assertEqual((p/MANIFEST).read_text(),'synthetic manifest');self.assertEqual((p/'blobs'/('sha256-'+'a'*64)).read_bytes(),b'synthetic blob');return dict(receipt)
   with patch('cwic.model_stage_r182.checked_bundle',side_effect=check):
    result=stage(src,root/'stage',expected_manifest='b'*64,executable=exe,expected_runtime=runtime,runtime_version='0.40.21',reviewed=True)
    self.assertFalse(result['activation']);self.assertFalse(result['runtime_compatibility_verified']);self.assertTrue((root/'stage'/'STAGING_RECEIPT.json').is_file())
    with self.assertRaises(ValueError):stage(src,root/'stage',expected_manifest='b'*64,executable=exe,expected_runtime=runtime,runtime_version='0.40.21',reviewed=True)
 def test_no_unreviewed_stage(self):
  with self.assertRaises(ValueError):stage('/missing','/missing',expected_manifest='x',executable='/missing',expected_runtime='x',runtime_version='0.40.21',reviewed=False)
if __name__=='__main__':unittest.main()
