"""Staged native isolation tests; synthetic accounts, no live providers."""
from unittest.mock import patch
from django.test import TestCase
from rest_framework.test import APIClient
from accounts.models import StudentUser
from .models import University,Department,AcademicUnit,AcademicMembership,Circle,CircleMembership,CirclePost,UserBlock

class M41CNative(TestCase):
    def setUp(self):
        self.a=StudentUser.objects.create_user(email='a241@example.test',password='NativeTestPass241!',email_verified=True)
        self.b=StudentUser.objects.create_user(email='b241@example.test',password='NativeTestPass241!',email_verified=True)
        u=University.objects.create(name='M41C synthetic university',code='u241');d=Department.objects.create(name='M41C synthetic department',code='d241');unit=AcademicUnit.objects.create(university=u,department=d,faculty='Science')
        for a in (self.a,self.b):AcademicMembership.objects.create(user=a,unit=unit,level='100',verified=True)
        self.c=Circle.objects.create(title='Synthetic group',university=u,department=d,creator=self.a,private=True)
        for a in (self.a,self.b):CircleMembership.objects.create(circle=self.c,user=a)
        self.p=CirclePost.objects.create(circle=self.c,author=self.a,body='Synthetic peer contribution')
        self.client=APIClient();self.client.force_authenticate(self.b)
    def test_scoped_peer_review(self):
        from types import SimpleNamespace
        from .collaboration import material_preview_data
        request=SimpleNamespace(user=self.b)
        with patch('cwic.collaboration.access',return_value=True),patch('accounts.academic_workspace_r141.fresh_user',return_value=self.b):
            result=material_preview_data(request,self.c.pk,self.p.pk);self.assertEqual(result.status_code,200);self.assertFalse(result.data['verified_academic_evidence'])
            UserBlock.objects.create(user=self.b,blocked=self.a)
            self.assertEqual(material_preview_data(request,self.c.pk,self.p.pk).status_code,404)
            UserBlock.objects.all().delete();self.p.withdrawn=True;self.p.save(update_fields=['withdrawn'])
            self.assertEqual(material_preview_data(request,self.c.pk,self.p.pk).status_code,404)
            self.p.withdrawn=False;self.p.save(update_fields=['withdrawn']);CircleMembership.objects.filter(circle=self.c,user=self.b).delete()
            self.assertEqual(material_preview_data(request,self.c.pk,self.p.pk).status_code,404)
