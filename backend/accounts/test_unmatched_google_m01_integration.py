from cryptography.fernet import Fernet
from django.test import TestCase, override_settings
from django.utils import timezone
from .models import StudentUser, CommerceReceiptM01, GoogleNotificationM01
from .commerce_rules_m01 import token_digest
from .unmatched_google_m01 import retain, reconcile


@override_settings(DEBUG=True,CW_GOOGLE_RTDN_SANDBOX=True,CW_GOOGLE_BILLING_SANDBOX=True,CW_GOOGLE_RTDN_SUBSCRIPTION='projects/test/subscriptions/cw')
class UnmatchedGoogleIntegration(TestCase):
    def setUp(self):
        c=override_settings(CW_GOOGLE_RTDN_ENCRYPTION_KEY=Fernet.generate_key().decode());c.enable();self.addCleanup(c.disable)
        self.msg={'kind':'subscriptionNotification','message_id':'fixture-id','token':'fixture-token','digest':token_digest('fixture-token')}
    def test_never_creates_account_or_receipt(self):
        row=retain(self.msg)
        self.assertEqual(retain(self.msg).pk,row.pk)
        self.assertEqual(reconcile(),{'waiting':1})
        self.assertFalse(CommerceReceiptM01.objects.exists())
        self.assertFalse(GoogleNotificationM01.objects.exists())
    def test_promotes_only_existing_bound_receipt(self):
        row=retain(self.msg)
        user=StudentUser.objects.create_user(email='unmatched@example.test',email_verified=True)
        receipt=CommerceReceiptM01.objects.create(user=user,provider='google',reference=self.msg['digest'],sandbox=True)
        self.assertEqual(reconcile(),{'promoted':1})
        row.refresh_from_db();self.assertEqual(row.ciphertext,'')
        self.assertEqual(GoogleNotificationM01.objects.get().receipt_id,receipt.pk)
        self.assertEqual(reconcile(),{})
