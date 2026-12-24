from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from .models import University, Department, AcademicUnit, AcademicMembership

class Membership056Y(TestCase):
    def test_request_does_not_self_verify(self):
        user=get_user_model().objects.create_user(email='member056y@example.test',email_verified=True,complimentary_lifetime=True)
        unit=AcademicUnit.objects.create(university=University.objects.create(code='synthetic056y',name='Synthetic University'),department=Department.objects.create(code='dep056y',name='Engineering'),faculty='Engineering')
        c=APIClient();c.force_authenticate(user)
        path='/api/v1/cwic/connect/membership/'
        self.assertEqual(c.get(path).data['status'],'missing')
        self.assertEqual(c.post(path,{'unit_id':unit.pk,'level':'300','verified':True},format='json').status_code,201)
        self.assertFalse(AcademicMembership.objects.get(user=user).verified)
        self.assertEqual(c.get(path).data['status'],'pending')
        self.assertEqual(c.post(path,{'unit_id':unit.pk,'level':'400'},format='json').status_code,409)
        self.assertEqual(c.get('/api/v1/cwic/connect/').status_code,403)
        AcademicMembership.objects.filter(user=user).update(verified=True)
        self.assertEqual(c.get(path).data['status'],'verified')
        self.assertEqual(c.get('/api/v1/cwic/connect/').status_code,200)
