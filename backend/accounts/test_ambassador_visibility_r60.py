from django.test import TestCase
from django.core.cache import cache
from rest_framework.test import APIClient
from cwic.models import University
from .models import StudentUser, AmbassadorAppointmentM12
from .business_m09 import designated_ambassador

class AmbassadorVisibilityR60(TestCase):
    def setUp(self):
        cache.clear()
        self.user=StudentUser.objects.create_user(email='designated-r60@example.test',password='StrongTest123!',email_verified=True)
        self.other=StudentUser.objects.create_user(email='ordinary-r60@example.test',password='StrongTest123!',email_verified=True,complimentary_lifetime=True)
        self.owner=StudentUser.objects.create_user(email='owner-r60@example.test',password='StrongTest123!',is_staff=True,is_superuser=True,email_verified=True)
        self.uni=University.objects.create(code='test-r60',name='Test campus')
        self.client=APIClient()
    def test_designation_not_membership(self):
        self.assertFalse(designated_ambassador(self.user));self.assertFalse(designated_ambassador(self.other))
        ap=AmbassadorAppointmentM12.objects.create(user=self.user,university=self.uni,role='lead',agreement_text='Synthetic',agreement_digest='a'*64,appointed_by=self.owner)
        for state in ('invited','accepted','active','suspended','ended'):
            ap.state=state;ap.save(update_fields=['state'])
            self.assertEqual(designated_ambassador(self.user),state in ('invited','accepted','active'))
            self.assertFalse(designated_ambassador(self.other))
    def test_centre_route_denies_ordinary_plus(self):
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get('/api/v1/auth/growth/ambassadors/?centre=1').status_code,403)
