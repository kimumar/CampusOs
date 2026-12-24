"""Staged Django/ORM acceptance: execute only in compatible nonproduction test runtime."""
from django.test import TestCase
from django.contrib.auth import get_user_model
from cwic.models import AcademicMembership,AcademicUnit,Department,University
from . import community_ambassador_m48a as c
from .community_ambassador_rules_m48a import CONSENT_VERSION,CONSENT_SHA256
from .models import CommunityAmbassadorMembershipM48A,AmbassadorAppointmentM12
from .business_m09 import designated_ambassador
class CommunityMembershipRuntime(TestCase):
 @classmethod
 def setUpTestData(cls):
  U=get_user_model();cls.owner=U.objects.create_user(email='owner-community@example.test',password='SyntheticOnly!23',is_staff=True,is_superuser=True,email_verified=True)
  cls.student=U.objects.create_user(email='student-community@example.test',password='SyntheticOnly!23',email_verified=True)
  cls.other=U.objects.create_user(email='other-community@example.test',password='SyntheticOnly!23',email_verified=True)
  cls.university=University.objects.create(code='community-test',name='Synthetic university');d=Department.objects.create(code='community-dept',name='Synthetic department');cls.unit=AcademicUnit.objects.create(university=cls.university,department=d,faculty='Synthetic')
  for user in (cls.student,cls.other):AcademicMembership.objects.create(user=user,unit=cls.unit,level='100',verified=True)
 def configure(self,enabled=True,capacity=1):return c.configure(self.owner,self.university.pk,'Synthetic region',capacity,enabled,'Test owner configuration',0)
 def enroll(self,user):return c.join(user,CONSENT_VERSION,CONSENT_SHA256,True)
 def test_default_closed_and_owner_only(self):
  with self.assertRaises(ValueError):self.enroll(self.student)
  with self.assertRaises(PermissionError):c.configure(self.student,self.university.pk,'Synthetic region',10,True,'Denied',0)
 def test_consent_idempotence_capacity_and_no_appointment(self):
  self.configure();before=self.student.ambassador_until
  with self.assertRaises(ValueError):c.join(self.student,CONSENT_VERSION,'invalid',True)
  row=self.enroll(self.student);self.assertEqual(self.enroll(self.student).pk,row.pk);self.assertEqual(CommunityAmbassadorMembershipM48A.objects.count(),1)
  with self.assertRaises(ValueError):self.enroll(self.other)
  self.student.refresh_from_db();self.assertEqual(self.student.ambassador_until,before);self.assertFalse(designated_ambassador(self.student));self.assertFalse(AmbassadorAppointmentM12.objects.filter(user=self.student).exists());self.assertIsNone(c.student_payload(self.other)['membership'])
 def test_leave_preserves_history_and_releases_capacity(self):
  self.configure();row=self.enroll(self.student);c.leave(self.student);row.refresh_from_db();self.assertEqual(row.state,'withdrawn');self.assertIsNotNone(row.ended_at);self.enroll(self.other)
 def test_suspension_does_not_allow_self_rejoin(self):
  self.configure();row=self.enroll(self.student);c.suspend(self.owner,row.pk,'Test suspension');self.assertFalse(c.student_payload(self.student)['membership']['currently_eligible'])
  with self.assertRaises(ValueError):self.enroll(self.student)
 def test_scope_change_and_stale_owner_revision(self):
  cohort=self.configure();self.enroll(self.student)
  AcademicMembership.objects.filter(user=self.student).update(verified=False);self.assertFalse(c.student_payload(self.student)['membership']['currently_eligible'])
  with self.assertRaises(ValueError):self.enroll(self.student)
  with self.assertRaises(ValueError):c.configure(self.owner,self.university.pk,'Region',1,False,'Stale',0)
  c.configure(self.owner,self.university.pk,'Region',1,False,'Close',cohort.revision);self.assertFalse(c.student_payload(self.other)['can_join'])
