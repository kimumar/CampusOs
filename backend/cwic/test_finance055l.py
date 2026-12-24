from django.test import TestCase
from django.utils import timezone
from unittest.mock import patch
from .models import ProviderCase055l
from .provider_cases055l import enqueue
import json,hmac,hashlib
class ProviderQueue055l(TestCase):
    def test_replayed_webhook_does_not_duplicate_case(self):
        raw=json.dumps({'event':'refund.processed','data':{'id':123}}).encode();sig=hmac.new(b'key',raw,hashlib.sha512).hexdigest()
        self.assertTrue(enqueue(raw,sig,'key'));self.assertTrue(enqueue(raw,sig,'key'))
        self.assertEqual(ProviderCase055l.objects.count(),1)
        self.assertEqual(ProviderCase055l.objects.get().status,'queued')
    def test_invalid_signature_does_not_create_case(self):
        with self.assertRaises(PermissionError):enqueue(b'{}','a'*128,'key')
        self.assertFalse(ProviderCase055l.objects.exists())
