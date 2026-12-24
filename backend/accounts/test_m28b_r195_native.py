"""R195 targeted isolated Django acceptance; no live transactions."""
from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone
from .models import StudentUser, CampusBusinessSettings
from .subscription055i import status

class FreshEntitlementPublication(TestCase):
    def setUp(self):
        self.now=timezone.now()
        self.user=StudentUser.objects.create_user(email='r195-fresh@example.test',email_verified=True)
        self.config=CampusBusinessSettings.current()
    @override_settings(CW_TRUST_ENABLED=True)
    def test_r195_status_reloads_stale_user_before_publication(self):
        self.user.paid_until=self.now+timedelta(days=2)
        self.user.save(update_fields=['paid_until'])
        stale=StudentUser.objects.get(pk=self.user.pk)
        before=status(stale,self.config)
        self.assertTrue(before['paid_access'])
        self.user.paid_until=self.now
        self.user.save(update_fields=['paid_until'])
        after=status(stale,self.config)
        self.assertFalse(after['paid_access'])
        self.assertFalse(after['features']['gigs'])
        self.assertGreater(after['entitlement_version'],before['entitlement_version'])

