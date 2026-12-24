"""Disposable native fixture; no payment or provider interaction."""
import hashlib
from django.test import TestCase,override_settings
from cwic.models import FinanceAttachment,University,Department,AcademicUnit,AcademicMembership
from .models import StudentUser
from . import campaigns_r64 as svc,merchant_directory_r69 as directory

@override_settings(CW_TRUST_ENABLED=False)
class GroupD69Native(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='owner-r69@example.invalid')
        self.merchant=StudentUser.objects.create_user(email='merchant-r69@example.invalid',email_verified=True)
        self.student=StudentUser.objects.create_user(email='student-r69@example.invalid',email_verified=True)
        p=svc.apply_partner(self.merchant,'Fixture business','Fixture services')
        content=b'fixture public listing consent and verification';self.digest=hashlib.sha256(content).hexdigest()
        FinanceAttachment.objects.create(sha256=self.digest,content=content,content_type='text/plain',size=len(content),uploaded_by=self.owner)
        self.identity=str(self.merchant.pk)
        self.partner=svc.review_partner(self.owner,self.identity,p.pk,'approve',self.digest)
        self.u=University.objects.create(code='r69-campus',name='Fixture campus')
        dept=Department.objects.create(code='r69-dept',name='Fixture department')
        self.unit=AcademicUnit.objects.create(university=self.u,department=dept,faculty='Fixture faculty')
    def publish(self,actor,expected=0,enabled=True):
        return directory.publish(actor,self.identity,expected,self.partner.pk,'Fixture public details','Campus','Public business number',self.u.pk,enabled,self.digest)
    def test_review_scope_revision_and_revocation(self):
        with self.assertRaises(PermissionError):self.publish(self.merchant)
        self.assertEqual(directory.directory(self.student),[])
        entry=self.publish(self.owner)
        with self.assertRaises(ValueError):self.publish(self.owner)
        self.assertEqual(directory.directory(self.student),[])
        AcademicMembership.objects.create(user=self.student,unit=self.unit,level='100',verified=True)
        rows=directory.directory(self.student);self.assertEqual(len(rows),1)
        self.assertEqual(set(rows[0]),{'name','description','location','contact'})
        self.publish(self.owner,entry.pk,False)
        self.assertEqual(directory.directory(self.student),[])
    def test_suspended_partner_hides_listing(self):
        self.publish(self.owner)
        AcademicMembership.objects.create(user=self.student,unit=self.unit,level='100',verified=True)
        self.assertEqual(len(directory.directory(self.student)),1)
        svc.review_partner(self.owner,self.identity,self.partner.pk,'suspend','Fixture suspension')
        self.assertEqual(directory.directory(self.student),[])
