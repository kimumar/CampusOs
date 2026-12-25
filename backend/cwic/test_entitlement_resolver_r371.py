from datetime import timedelta
from unittest.mock import patch
from django.test import SimpleTestCase
from django.utils import timezone
from .entitlement_resolver_r371 import capability, resolve
from .subscription_rules055i import offline_hours, snapshot
from .test_entitlement_consumer_inventory_r193 import user


def _decisions(account, now=None):
    result = snapshot(account, now)
    result['features'] = dict(result['features'])
    result['features']['gigs'] = bool(result['paid_access'])
    result['features']['opportunities'] = bool(result['paid_access'])
    result['paid_features'] = ['gigs', 'opportunities']
    result['maintenance_mode'] = False
    result['remote_disabled_features'] = []
    return result


class EntitlementResolverR371(SimpleTestCase):
    def test_offline_hours_cancelled(self):
        self.assertEqual(offline_hours(48, signed=True), 0)
        self.assertEqual(offline_hours(24, signed=False), 0)

    @patch('cwic.access056.decisions', side_effect=_decisions)
    def test_free_stays_free_when_disconnected(self, _mock):
        now = timezone.now()
        free = user(email_verified=True)
        online = resolve(free, now, connected=True)
        offline = resolve(free, now, connected=False)
        self.assertFalse(online['paid_access'])
        self.assertFalse(offline['paid_access'])
        self.assertFalse(offline['premium'])
        self.assertEqual(offline['offline_hours'], 0)

    @patch('cwic.access056.decisions', side_effect=_decisions)
    @patch('cwic.access056.allowed', return_value=True)
    def test_plus_sponsored_complimentary_lifetime_premium_only_when_connected(self, _allowed, _mock):
        now = timezone.now()
        plus = user(paid_until=now + timedelta(days=2), email_verified=True)
        sponsored = user(sponsored_until=now + timedelta(days=2), email_verified=True)
        complimentary = user(complimentary_until=now + timedelta(days=2), email_verified=True)
        lifetime = user(complimentary_lifetime=True, email_verified=True)
        for account in (plus, sponsored, complimentary, lifetime):
            self.assertTrue(resolve(account, now, connected=True)['paid_access'])
            disconnected = resolve(account, now, connected=False)
            self.assertFalse(disconnected['paid_access'])
            self.assertFalse(disconnected['premium'])
            self.assertFalse(capability(account, 'gigs', now, connected=False))

    @patch('cwic.access056.decisions', side_effect=_decisions)
    def test_expired_plus_downgrades_without_removing_academic_state_flags(self, _mock):
        now = timezone.now()
        expired = user(paid_until=now - timedelta(minutes=1), email_verified=True)
        result = resolve(expired, now, connected=True)
        self.assertFalse(result['paid_access'])
        self.assertIn(result['state'], {'expired', 'no_trial', 'trial'})
        self.assertTrue(result['features'].get('account'))
