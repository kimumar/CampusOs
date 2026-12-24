import unittest
from dataclasses import replace
from contextlib import nullcontext
from unittest.mock import patch
from .feature_catalogue056 import CATALOGUE, validate, tier_features, SWITCHABLE, SIGNALS, NOTIFICATIONS
from .subscription_rules055i import FEATURES
from .worklife_health056 import check_link
from accounts.owner_navigation056 import BOARDS

class FeatureCatalogueTests(unittest.TestCase):
    def test_existing_contract(self):
        self.assertEqual(FEATURES,{'account','academics','pulse','gigs','cv','connect','connect_integration','circles','opportunities','worklife'})
        self.assertEqual(tier_features('paid'),{'gigs','cv','opportunities'})
        self.assertEqual(tier_features('academic'),{'academics','pulse','connect_integration'})
        self.assertEqual(tier_features('free'),{'account','connect','circles','worklife'})
        from accounts.remote_enforcement_rules_r36 import ACADEMIC_SWITCHES
        self.assertEqual(SWITCHABLE,{'connect','connect_integration','circles','opportunities','worklife','academics','pulse','gigs','cv'}|ACADEMIC_SWITCHES)
        self.assertEqual(NOTIFICATIONS,{'connect','circle','opportunity'})
        self.assertEqual(SIGNALS['circle.session.scheduled'],('circles','circle','session_id'))
        self.assertTrue(validate(board_keys={b.key for b in BOARDS}))
    def test_reject_invalid_registration(self):
        base=CATALOGUE[0]
        for rows in [CATALOGUE+(base,), (replace(base,tier='unknown'),), (replace(base,root='inbox'),), (replace(base,notification='bad'),)]:
            with self.assertRaises(ValueError):validate(rows)
        with self.assertRaises(ValueError):validate(board_keys={'missing'})
    @patch('cwic.worklife_health056.source_admission',side_effect=lambda host:nullcontext(lambda:None))
    @patch('cwic.worklife_health056.resolve_public')
    @patch('cwic.worklife_health056.PinnedConnection')
    def test_health_never_follows_redirect(self,conn,dns,admission):
        dns.return_value=['8.8.8.8'];http=conn.return_value
        for status,expected in [(200,'reachable'),(404,'missing'),(302,'redirect'),(429,'unknown'),(405,'unknown')]:
            http.getresponse.return_value.status=status
            self.assertEqual(check_link('https://worklife-tools.online/tool'),expected)
        self.assertEqual(http.request.call_count,5)
        self.assertEqual(http.close.call_count,5)
        self.assertEqual(check_link('https://other.example/tool'),'invalid')
        self.assertEqual(http.request.call_count,5)
