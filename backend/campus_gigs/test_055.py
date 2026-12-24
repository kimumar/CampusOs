from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.contrib.auth import get_user_model
from .models import MaintenanceRun
from .recovery044 import candidate_lane
from types import SimpleNamespace

class LocalHealth055(SimpleTestCase):
    @override_settings(DEBUG=True)
    def test_health_development_only(self):
        self.assertEqual(self.client.get('/local-health055/').json(),{'service':'campus-walk-local','status':'ok'})
    @override_settings(DEBUG=False)
    def test_health_hidden_in_production(self):
        self.assertEqual(self.client.get('/local-health055/').status_code,404)
    def test_hard_exclusions_not_retried(self):
        for reason in ('upfront_fee','closed_application','geographic_exclusion'):
            self.assertIsNone(candidate_lane(SimpleNamespace(review_status='auto_excluded',description=reason+'; eligibility: excluded')))
