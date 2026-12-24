"""Prepared Django tests; native runtime is required before release."""
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta
from cwic.models import University,Department,AcademicUnit,AcademicMembership
from .business_m09 import publish,appoint,respond
from .business_rules_m09 import defaults
from .ambassador_lifecycle_m12 import transition
from cwic.subscription_rules055i import snapshot

class ServiceLifecycleRuntime(TestCase):
    @classmethod
    def setUpTestData(cls):
        U=get_user_model();cls.owner=U.objects.create_user(email='service-owner@example.test',password='SyntheticOnly!23',is_staff=True,is_superuser=True,email_verified=True)
        cls.student=U.objects.create_user(email='service-student@example.test',password='SyntheticOnly!23',email_verified=True)
        u=University.objects.create(code='service-u',name='Synthetic University');d=Department.objects.create(code='service-d',name='Synthetic Department');unit=AcademicUnit.objects.create(university=u,department=d,faculty='Synthetic')
        AcademicMembership.objects.create(user=cls.student,unit=unit,level='100',verified=True)
        p=defaults();p['founding_university_ids']=[u.pk];publish(cls.owner,p,'Synthetic policy',0)
    def test_service_lifecycle(self):
        a=appoint(self.owner,self.student.pk,'lead','Synthetic service agreement')
        expiry=timezone.now()+timedelta(days=30)
        with self.assertRaises(ValueError):transition(self.owner,a.pk,'activate','No consent',expiry)
        respond(self.student,a.pk,a.agreement_digest)
        with self.assertRaises(PermissionError):transition(self.student,a.pk,'activate','Denied',expiry)
        transition(self.owner,a.pk,'activate','Approved',expiry);self.student.refresh_from_db();self.assertEqual(self.student.ambassador_until,expiry);self.assertTrue(snapshot(self.student,timezone.now())['paid_access'])
        self.student.complimentary_lifetime=True;self.student.save(update_fields=['complimentary_lifetime'])
        transition(self.owner,a.pk,'suspend','Reviewed');self.student.refresh_from_db();self.assertIsNone(self.student.ambassador_until);self.assertTrue(self.student.complimentary_lifetime)
        transition(self.owner,a.pk,'reinstate','Approved',expiry);transition(self.owner,a.pk,'end','Completed');self.student.refresh_from_db();self.assertIsNone(self.student.ambassador_until);self.assertTrue(self.student.complimentary_lifetime)
