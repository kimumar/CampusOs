"""Staged isolated Django acceptance. Do not run against live data."""
import hashlib
from datetime import timedelta
from django.test import TestCase,RequestFactory,override_settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError,transaction
from django.utils import timezone
from cwic.models import AcademicMembership,AcademicUnit,Department,University
from . import appointment_credential_m48b as letters,community_credential_m48b as sharing
from .appointment_credential_rules_m48b import snapshot_digest,CONSENT_DIGEST
from .community_credential_rules_m48b import CONSENT_DIGEST as TRAINING_DIGEST
from .models import AmbassadorAppointmentM12 as Appointment,AmbassadorServicePeriodM12 as Period,BusinessPolicyM09,CommunityTrainingCredentialM48B as Credential
from .business_rules_m09 import defaults

@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=False)
class AppointmentCredentialRuntime(TestCase):
    @classmethod
    def setUpTestData(cls):
        U=get_user_model();cls.owner=U.objects.create_superuser(email='owner-r316@example.test',password='SyntheticOnlyR316!',email_verified=True)
        cls.a=U.objects.create_user(email='student-a-r316@example.test',password='SyntheticOnlyR316!',email_verified=True)
        cls.b=U.objects.create_user(email='student-b-r316@example.test',password='SyntheticOnlyR316!',email_verified=True)
        cls.uni=University.objects.create(code='r316-uni',name='Synthetic university');dept=Department.objects.create(code='r316-dept',name='Synthetic department');cls.unit=AcademicUnit.objects.create(university=cls.uni,department=dept,faculty='Synthetic')
        for u in (cls.a,cls.b):AcademicMembership.objects.create(user=u,unit=cls.unit,verified=True,level='100')
        cls.policy=BusinessPolicyM09.objects.create(configuration=defaults(),effective_at=timezone.now(),actor=cls.owner,reason='Synthetic test fixture')
    def setUp(self):
        now=timezone.now();self.app=Appointment.objects.create(user=self.a,university=self.uni,role='lead',state='active',agreement_text='Synthetic agreement',agreement_digest=hashlib.sha256(b'Synthetic agreement').hexdigest(),appointed_by=self.owner,accepted_at=now-timedelta(days=2),activated_at=now-timedelta(days=1),service_until=now+timedelta(days=2),policy=self.policy)
        self.period=Period.objects.create(appointment=self.app,starts_at=self.app.activated_at,expires_at=self.app.service_until)
    def issue(self):return letters.issue(self.owner,self.app.pk,snapshot_digest(letters.snapshot(self.app)),'Reviewed appointment')
    def verify(self,token):return sharing.public_verify(RequestFactory().get('/verify/',secure=True,REMOTE_ADDR='192.0.2.2'),token)
    def test_owner_review_current_service_and_idempotency(self):
        d=snapshot_digest(letters.snapshot(self.app))
        with self.assertRaises(PermissionError):letters.issue(self.b,self.app.pk,d,'Denied')
        with self.assertRaises(ValueError):letters.issue(self.owner,self.app.pk,'0'*64,'Stale')
        record=self.issue();self.assertEqual(self.issue().pk,record.pk);self.assertIsNone(record.membership_id);self.assertEqual(record.appointment_id,self.app.pk)
        self.a.refresh_from_db();self.assertIsNone(self.a.ambassador_until);self.assertEqual(Appointment.objects.count(),1)
    def test_no_inferred_period_or_expired_invitation(self):
        self.period.delete()
        with self.assertRaises(ValueError):self.issue()
        self.app.state='invited';self.app.save(update_fields=['state'])
        with self.assertRaises(ValueError):self.issue()
    def test_account_isolation_consent_type_rotation_and_revocation(self):
        record=self.issue()
        self.assertEqual(letters.private_payload(self.b)['records'],[]);self.assertEqual(letters.private_payload(self.b)['portfolio'],[]);self.assertEqual(sharing.private_payload(self.a)['records'],[])
        with self.assertRaises(Credential.DoesNotExist):sharing.share(self.b,record.pk,1,True,CONSENT_DIGEST)
        with self.assertRaises(ValueError):sharing.share(self.a,record.pk,1,True,TRAINING_DIGEST)
        record=sharing.share(self.a,record.pk,1,True,CONSENT_DIGEST);token=record.public_token
        response=self.verify(token);self.assertEqual(response.status_code,200);self.assertIn(b'Valid',response.content);self.assertIn(b'lead',response.content);self.assertNotIn(self.a.email.encode(),response.content);self.assertNotIn(self.app.agreement_text.encode(),response.content)
        record=sharing.share(self.a,record.pk,record.revision,False,'');self.assertEqual(self.verify(token).status_code,404)
        record=sharing.share(self.a,record.pk,record.revision,True,CONSENT_DIGEST);self.assertNotEqual(token,record.public_token)
        record=sharing.revoke(self.owner,record.pk,record.revision,'Correction');self.assertIn(b'Revoked',self.verify(record.public_token).content);new=self.issue();self.assertEqual(new.supersedes_id,record.pk)
    def test_suspension_changes_current_verification_status(self):
        record=self.issue();record=sharing.share(self.a,record.pk,record.revision,True,CONSENT_DIGEST)
        self.app.state='suspended';self.app.save(update_fields=['state']);self.assertIn(b'Inactive',self.verify(record.public_token).content)
        with self.assertRaises(ValueError):sharing.share(self.a,record.pk,record.revision,True,CONSENT_DIGEST)
        data=letters.private_payload(self.a);self.assertEqual(data['records'][0]['status'],'inactive');self.assertIsNone(data['portfolio'][0]['recorded_service_seconds'])
    def test_portfolio_uses_only_observed_intervals_and_private_export(self):
        self.issue();data=letters.private_payload(self.a);self.assertEqual(len(data['portfolio']),1);self.assertGreaterEqual(data['portfolio'][0]['recorded_service_seconds'],86400);self.assertLess(data['portfolio'][0]['recorded_service_seconds'],90000)
        text=letters.export_text(data);self.assertIn('Recorded elapsed service',text);self.assertNotIn(self.a.email,text);self.assertNotIn(self.app.agreement_text,text)
    def test_exactly_one_subject_required_by_database(self):
        record=self.issue()
        with self.assertRaises(IntegrityError),transaction.atomic():Credential.objects.filter(pk=record.pk).update(appointment=None)
