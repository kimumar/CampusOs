"""Database integration tests for the isolated Windows/CI Django suite.
Not provider live tests; provider calls are mocked.
"""
from datetime import timedelta
from unittest.mock import patch
from cryptography.fernet import Fernet
from django.test import TestCase,override_settings
from django.utils import timezone
from .models import StudentUser,CommerceReceiptM01,GoogleNotificationM01
from .commerce_rules_m01 import token_digest
from .google_billing_m01 import GoogleUnavailable
from .rtdn_queue_m01 import enqueue,process

@override_settings(DEBUG=True,CW_GOOGLE_RTDN_SANDBOX=True,CW_GOOGLE_BILLING_SANDBOX=True,CW_GOOGLE_RTDN_SUBSCRIPTION='projects/test/subscriptions/cw')
class QueueIntegration(TestCase):
    def setUp(self):
        c=override_settings(CW_GOOGLE_RTDN_ENCRYPTION_KEY=Fernet.generate_key().decode());c.enable();self.addCleanup(c.disable)
        self.user=StudentUser.objects.create_user(email='queue@example.test',email_verified=True)
        self.msg={'kind':'subscriptionNotification','message_id':'123','token':'synthetic-token','digest':token_digest('synthetic-token')}
        self.receipt=CommerceReceiptM01.objects.create(user=self.user,provider='google',reference=self.msg['digest'],sandbox=True)
    def test_duplicate_event(self):
        self.assertEqual(enqueue(self.msg,self.receipt).pk,enqueue(self.msg,self.receipt).pk)
        self.assertEqual(GoogleNotificationM01.objects.count(),1)
    def test_success_clears_ciphertext(self):
        row=enqueue(self.msg,self.receipt)
        with patch('accounts.rtdn_queue_m01.verify_purchase') as verify:
            self.assertEqual(process(),{'done':1});verify.assert_called_once()
        row.refresh_from_db();self.assertEqual(row.ciphertext,'');self.assertEqual(row.state,'done')
        self.user.refresh_from_db();self.assertIsNone(self.user.paid_until)
    def test_network_failure_and_retry(self):
        row=enqueue(self.msg,self.receipt)
        with patch('accounts.rtdn_queue_m01.verify_purchase',side_effect=GoogleUnavailable):self.assertEqual(process(),{'pending':1})
        row.refresh_from_db();self.assertEqual(row.attempts,1);self.assertGreater(row.due_at,timezone.now())
        self.assertEqual(process(),{})
    def test_expired_lease_can_resume(self):
        row=enqueue(self.msg,self.receipt);GoogleNotificationM01.objects.filter(pk=row.pk).update(state='running',lease_id='old',lease_until=timezone.now()-timedelta(minutes=1),attempts=1)
        with patch('accounts.rtdn_queue_m01.verify_purchase'):self.assertEqual(process(),{'done':1})
        row.refresh_from_db();self.assertEqual(row.attempts,2)
    def test_live_receipt_not_allowed(self):
        self.receipt.sandbox=False;self.receipt.save(update_fields=['sandbox'])
        with self.assertRaises(ValueError):enqueue(self.msg,self.receipt)
