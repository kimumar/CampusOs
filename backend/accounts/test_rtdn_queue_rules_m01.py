import unittest
from cryptography.fernet import Fernet
from .rtdn_queue_rules_m01 import event_key,seal,unseal,retry_delay,MAX_ATTEMPTS
from .commerce_rules_m01 import token_digest

class QueueRulesTests(unittest.TestCase):
    def setUp(self):self.key=Fernet.generate_key().decode();self.token='synthetic-purchase-token';self.digest=token_digest(self.token)
    def test_round_trip(self):
        c=seal(self.key,self.token);self.assertNotIn(self.token,c);self.assertEqual(unseal(self.key,c,self.digest),self.token)
    def test_wrong_key(self):
        with self.assertRaises(ValueError):unseal(Fernet.generate_key().decode(),seal(self.key,self.token),self.digest)
    def test_wrong_identity(self):
        with self.assertRaises(ValueError):unseal(self.key,seal(self.key,self.token),token_digest('other'))
    def test_invalid_key(self):
        with self.assertRaises(ValueError):seal('invalid',self.token)
    def test_event_identity(self):
        self.assertEqual(event_key('sub','1'),event_key('sub','1'));self.assertNotEqual(event_key('sub','1'),event_key('sub2','1'))
    def test_retry_bounded(self):
        delays=[retry_delay(i).total_seconds() for i in range(1,MAX_ATTEMPTS+1)];self.assertEqual(delays,sorted(delays));self.assertLessEqual(max(delays),3600)
        with self.assertRaises(ValueError):retry_delay(MAX_ATTEMPTS+1)
