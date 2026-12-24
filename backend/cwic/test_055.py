from datetime import timedelta
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from .models import University,Department,AcademicUnit,AcademicMembership,Circle,CircleMembership,Announcement

class Student055(TestCase):
    def setUp(self):
        U=get_user_model();now=timezone.now()
        self.owner=U.objects.create_user(email='owner055@example.test',email_verified=True,paid_until=now+timedelta(days=1))
        self.other=U.objects.create_user(email='other055@example.test',email_verified=True,paid_until=now+timedelta(days=1))
        u=University.objects.create(code='u055',name='University A');v=University.objects.create(code='v055',name='University B');d=Department.objects.create(code='d055',name='Engineering')
        a=AcademicUnit.objects.create(university=u,department=d,faculty='Engineering');b=AcademicUnit.objects.create(university=v,department=d,faculty='Engineering')
        AcademicMembership.objects.create(user=self.owner,unit=a,level='300',verified=True)
        AcademicMembership.objects.create(user=self.other,unit=b,level='300',verified=True)
        self.circle=Circle.objects.create(department=d,university=u,creator=self.owner,title='Revision')
        CircleMembership.objects.create(circle=self.circle,user=self.owner)
        self.announcement=Announcement.objects.create(university=u,unit=a,level='300',publisher=self.owner,title='Assignment',body='Review chapter 2',expires_at=now+timedelta(days=1))
        self.client=APIClient();self.client.force_authenticate(self.owner)
    def test_objective_and_scope(self):
        path=f'/api/v1/cwic/circles/{self.circle.pk}/objectives/'
        created=self.client.post(path,{'title':'Chapter 2'},format='json');self.assertEqual(created.status_code,201)
        self.assertEqual(self.client.post(path,{'id':created.data['id'],'completed':True},format='json').status_code,200)
        self.assertTrue(self.client.get(path).data['results'][0]['completed'])
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(path).status_code,404)
        self.assertEqual(self.client.post(path,{'title':'Invalid'},format='json').status_code,404)
    def test_preview_scope(self):
        path=f'/api/v1/cwic/connect/{self.announcement.pk}/import-preview/'
        self.assertEqual(self.client.get(path).status_code,200)
        self.client.force_authenticate(self.other);self.assertEqual(self.client.get(path).status_code,404)
