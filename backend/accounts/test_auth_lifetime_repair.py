from datetime import timedelta
from django.test import TestCase
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient
from .models import StudentUser

class AuthLifetimeRepairTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.password = "StrongPassword!1234"
        self.user = StudentUser.objects.create_user(email="complimentary@example.com", password=self.password, email_verified=True)
        self.user.trial_started_at = timezone.now() - timedelta(days=10)
        self.user.trial_expires_at = timezone.now() - timedelta(days=7)
        self.user.complimentary_lifetime = True
        self.user.save()

    def test_complimentary_access_survives_expired_trial(self):
        self.assertTrue(self.user.has_academic_access)
        self.client.force_authenticate(user=self.user)
        response = self.client.get("/api/v1/auth/me/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["academic_access"])
        self.assertTrue(response.data["complimentary_lifetime"])

    def test_noncomplimentary_expired_user_is_restricted(self):
        self.user.complimentary_lifetime = False
        self.user.save(update_fields=["complimentary_lifetime"])
        self.assertFalse(self.user.has_academic_access)

    def test_login_does_not_share_registration_throttle(self):
        from unittest.mock import patch
        from .auth_throttles import RegisterThrottle
        # Patch the throttle method directly: DRF caches configured rates.
        with patch.object(RegisterThrottle, "get_rate", return_value="1/hour"):
            # Force register bucket exhaustion, but login remains independent.
            self.client.post("/api/v1/auth/register/", {"email": "other@example.com", "password": self.password})
            self.assertEqual(self.client.post("/api/v1/auth/register/", {"email": "another@example.com", "password": self.password}).status_code, 429)
            response = self.client.post("/api/v1/auth/login/", {"email": self.user.email, "password": self.password})
            self.assertEqual(response.status_code, 200)
