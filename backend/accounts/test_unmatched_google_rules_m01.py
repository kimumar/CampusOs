import unittest
from types import SimpleNamespace
from .unmatched_google_rules_m01 import validate_message, matching_identity, waiting_delay
from .commerce_rules_m01 import token_digest


class UnmatchedGoogleRules(unittest.TestCase):
    def setUp(self):
        self.digest=token_digest('fixture-token')
        self.msg={'kind':'subscriptionNotification','message_id':'fixture-id','token':'fixture-token','digest':self.digest}
    def test_valid(self):
        self.assertEqual(validate_message(self.msg,'sub')[1],self.digest)
    def test_wrong_digest(self):
        with self.assertRaises(ValueError):validate_message(dict(self.msg,digest='wrong'),'sub')
    def test_wrong_kind(self):
        with self.assertRaises(ValueError):validate_message(dict(self.msg,kind='test'),'sub')
    def test_wrong_environment(self):
        row=SimpleNamespace(token_digest=self.digest,sandbox=True,kind=self.msg['kind'])
        with self.assertRaises(ValueError):matching_identity(row,digest=self.digest,sandbox=False,kind=self.msg['kind'])
    def test_retry_cap(self):
        self.assertLessEqual(waiting_delay(100).total_seconds(),86400)
        with self.assertRaises(ValueError):waiting_delay(0)
    def test_matching(self):
        row=SimpleNamespace(token_digest=self.digest,sandbox=True,kind=self.msg['kind'])
        matching_identity(row,digest=self.digest,sandbox=True,kind=self.msg['kind'])
