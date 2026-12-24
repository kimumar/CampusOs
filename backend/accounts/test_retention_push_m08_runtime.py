"""Runtime-only mocked consent tests. No real FCM or email."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from .models import StudentUser,GrowthConsentM03
from cwic.models import OptionalConsent055n,PolicyDocument,NotificationPreference
from .retention_push_m08 import eligible,deliver,PURPOSE

@override_settings(CW_TRUST_ENABLED=False)
class RetentionPushRuntime(TestCase):
    def setUp(self):
        self.user=StudentUser.objects.create_user(email='reminder@example.test',password='SyntheticReminderM08!',email_verified=True)
        self.now=timezone.now();GrowthConsentM03.objects.create(user=self.user,opted_in=True,consent_changed_at=self.now,last_activity_at=self.now-timedelta(days=4),next_review_at=self.now,prompt_code='return_focus')
    def test_separate_opt_in_and_preferences(self):
        self.assertFalse(eligible(self.user,self.now))
        doc=PolicyDocument.objects.create(key=PURPOSE,version=1,title='Optional study push',body='Synthetic consent.',published_at=self.now)
        OptionalConsent055n.objects.create(user=self.user,document=doc,granted=True)
        self.assertFalse(eligible(self.user,self.now))
        NotificationPreference.objects.create(user=self.user,remote_enabled=True)
        self.assertTrue(eligible(self.user,self.now))
        OptionalConsent055n.objects.create(user=self.user,document=doc,granted=False)
        self.assertFalse(eligible(self.user,self.now))
    @patch('accounts.retention_push_m08.enabled',return_value=False)
    @patch('accounts.retention_push_m08.send')
    def test_default_disabled(self,send,_):
        self.assertEqual(deliver()['sent'],0);send.assert_not_called()
