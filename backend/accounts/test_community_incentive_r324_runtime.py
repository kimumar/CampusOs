"""Staged isolated database acceptance; not executed by R324."""
import hashlib
from datetime import timedelta
from django.test import TestCase,override_settings
from django.utils import timezone
from cwic.models import AcademicMembership,AcademicUnit,Department,University,DomainEvent
from .models import StudentUser,AmbassadorAppointmentM12,CommunityTrainingProgressM48B,StudentCommissionM01,CommerceReceiptM01,RewardLedgerEntryM14
from .community_training_rules_m48b import MODULES,digest,context_key
from .community_training_m48b import submit
from .community_ambassador_m48a import student_payload
from .community_incentive_m48c import risk_report,review_risk
from .community_outreach_reporting_m48c import focus_retention
@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=False)
class R324Runtime(TestCase):
 def setUp(self):
  self.now=timezone.now();self.owner=StudentUser.objects.create_superuser(email='r324-owner@example.test',password='SyntheticR324!')
  self.uni=University.objects.create(code='r324-u',name='Test university');self.other=University.objects.create(code='r324-other',name='Other university')
  self.unit=AcademicUnit.objects.create(university=self.uni,department=Department.objects.create(code='r324-d',name='Test department'),faculty='Test')
  self.a=self.student('a');self.b=self.student('b');agreement='Synthetic training agreement'
  self.app=AmbassadorAppointmentM12.objects.create(user=self.a,university=self.uni,role='lead',state='accepted',agreement_text=agreement,agreement_digest=hashlib.sha256(agreement.encode()).hexdigest(),accepted_at=self.now,appointed_by=self.owner)
 def student(self,n):
  u=StudentUser.objects.create_user(email=f'r324-{n}@example.test',password='SyntheticR324!',email_verified=True)
  AcademicMembership.objects.create(user=u,unit=self.unit,verified=True,level='100');return u
 def test_founding_only_all_modules_and_replay(self):
  ctx=context_key('founding',self.app.pk);self.assertEqual(len(student_payload(self.a)['training']),5)
  for m,(_,_,items) in MODULES.items():
   right=[q[2] for q in items];wrong=[(x+1)%3 for x in right]
   self.assertIsNone(submit(self.a,m,digest(m),wrong,True,ctx).completed_at)
   r=submit(self.a,m,digest(m),right,True,ctx);self.assertIsNotNone(r.completed_at);self.assertIsNone(r.membership_id);self.assertEqual(r.appointment_id,self.app.pk)
   self.assertEqual(submit(self.a,m,digest(m),right,True,ctx).attempts,2)
  self.assertEqual(CommunityTrainingProgressM48B.objects.count(),5);self.assertEqual(RewardLedgerEntryM14.objects.count(),0);self.a.refresh_from_db();self.assertIsNone(self.a.ambassador_until)
 def test_stale_context_wrong_account_and_suspension(self):
  m='product';right=[q[2] for q in MODULES[m][2]];ctx=context_key('founding',self.app.pk)
  with self.assertRaises(PermissionError):submit(self.b,m,digest(m),right,True,ctx)
  with self.assertRaises(PermissionError):submit(self.a,m,digest(m),right,True)
  with self.assertRaises(PermissionError):submit(self.a,m,digest(m),right,True,context_key('founding',self.app.pk+1))
  self.app.state='suspended';self.app.save(update_fields=['state'])
  with self.assertRaises(PermissionError):submit(self.a,m,digest(m),right,True,ctx)
  self.assertEqual(CommunityTrainingProgressM48B.objects.count(),0)
 def test_owner_risk_review_audit_only(self):
  receipt=CommerceReceiptM01.objects.create(provider='paystack',reference='synthetic-r324',user=self.a,sandbox=True,amount_kobo=30000)
  c=StudentCommissionM01.objects.create(receipt=receipt,referrer=self.a,period=1,amount_kobo=5000)
  now=timezone.now()+timedelta(seconds=1)
  self.assertEqual(risk_report(self.owner,self.other,now)['findings'],[])
  with self.assertRaises(PermissionError):risk_report(self.b,self.uni,now)
  f=risk_report(self.owner,self.uni,now)['findings'][0];self.assertIn('self_referral',f['flags']);self.assertIn('sandbox_receipt',f['flags'])
  with self.assertRaises(ValueError):review_risk(self.owner,self.uni,now,c.pk,'0'*64,0,'investigate','Synthetic reason')
  review_risk(self.owner,self.uni,now,c.pk,f['witness'],0,'investigate','Synthetic reason');review_risk(self.owner,self.uni,now,c.pk,f['witness'],0,'investigate','Synthetic reason')
  f=risk_report(self.owner,self.uni,now)['findings'][0];self.assertEqual(f['decision'],'investigate')
  review_risk(self.owner,self.uni,now,c.pk,f['witness'],f['review_revision'],'false_positive','Synthetic correction')
  self.assertEqual(DomainEvent.objects.filter(kind='business.referral_risk_review_m48c').count(),2);c.refresh_from_db();self.assertEqual(c.amount_kobo,5000);self.assertEqual(RewardLedgerEntryM14.objects.count(),0)
 def test_registration_cohort_without_consent_is_unknown(self):
  StudentUser.objects.filter(pk__in=[self.a.pk,self.b.pk]).update(date_joined=self.now-timedelta(days=40))
  rows=focus_retention(self.owner,self.uni,self.now,registration_cohort=True)
  self.assertEqual([(r['mature'],r['observable'],r['unknown']) for r in rows],[(2,0,2),(2,0,2)])
