"""Staged isolated ORM cases; run with the existing consolidated Django suite."""
from .test_community_incentive_r324_runtime import R324Runtime
from .community_training_m48b import submit
from .community_training_rules_m48b import MODULES,digest,context_key
from .community_credential_rules_m48b import module_digest,curriculum_digest,CONSENT_DIGEST
from .community_credential_m48b import issue_optional,private_payload,share,revoke
from .appointment_credential_m48b import private_payload as letters
from .models import CommunityTrainingCredentialM48B,RewardLedgerEntryM14
class OptionalTrainingRuntime(R324Runtime):
 def test_one_optional_module_and_idempotent_record(self):
  ctx=context_key('founding',self.app.pk);m='product';right=[q[2] for q in MODULES[m][2]]
  self.assertTrue(all(not x['required'] for x in __import__('accounts.community_ambassador_m48a',fromlist=['student_payload']).student_payload(self.a)['training']))
  with self.assertRaises(ValueError):issue_optional(self.owner,'founding',self.app.pk,m,module_digest(m),'No evidence yet')
  submit(self.a,m,digest(m),right,True,ctx)
  r=issue_optional(self.owner,'founding',self.app.pk,m,module_digest(m),'Reviewed');self.assertEqual(r.pk,issue_optional(self.owner,'founding',self.app.pk,m,module_digest(m),'Reviewed').pk)
  self.assertEqual(len(r.completed_modules),1);self.assertEqual(private_payload(self.a)['records'][0]['record_kind'],'module');self.assertEqual(private_payload(self.b)['records'],[]);self.assertEqual(letters(self.a)['records'],[])
  with self.assertRaises(ValueError):issue_optional(self.owner,'founding',self.app.pk,'all',curriculum_digest(),'Incomplete')
  with self.assertRaises(PermissionError):issue_optional(self.b,'founding',self.app.pk,m,module_digest(m),'Not owner')
  r=share(self.a,r.pk,r.revision,True,CONSENT_DIGEST);self.assertIsNotNone(r.public_token);r=revoke(self.owner,r.pk,r.revision,'Correction');self.assertEqual(private_payload(self.a)['records'][0]['status'],'revoked')
  self.assertEqual(RewardLedgerEntryM14.objects.count(),0);self.a.refresh_from_db();self.assertIsNone(self.a.ambassador_until)
