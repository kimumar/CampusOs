from django.test import TestCase
from rest_framework.test import APIClient
from accounts.models import StudentUser
from django.utils import timezone
from datetime import timedelta

class AIPlatformIndexTests(TestCase):
    def test_authenticated_directory_not_fictional_job(self):
        user = StudentUser.objects.create_user(email='ai032@example.com', password='GoodLongPassword#32', email_verified=True, paid_until=timezone.now() + timedelta(days=35))
        client = APIClient(); client.force_authenticate(user=user)
        response = client.get('/api/v1/gigs/ai-platforms/')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['vacancies_verified'])
        self.assertTrue(any(p['name'] == 'micro1' for p in response.data['platforms']))
