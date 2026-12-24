import unittest
from datetime import datetime, timedelta, timezone
from .host_supervision_rules_m17 import (
    normalize_host_identity, lease_scope, may_renew, may_takeover, observation_key,
)


class HostSupervisionRulesM17Tests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 7, tzinfo=timezone.utc)
        self.host = normalize_host_identity('synthetic-host-a')

    def test_host_identity_is_stable_digest(self):
        self.assertEqual(self.host, normalize_host_identity('synthetic-host-a'))
        self.assertNotEqual(self.host, normalize_host_identity('synthetic-host-b'))
        self.assertEqual(lease_scope(self.host), 'host:' + self.host)

    def test_live_lease_only_renews_for_same_instance(self):
        until = self.now + timedelta(seconds=90)
        self.assertTrue(may_renew(current_host=self.host, current_instance='a'*32,
            lease_until=until, now=self.now, host_id=self.host, instance_id='a'*32))
        self.assertFalse(may_renew(current_host=self.host, current_instance='a'*32,
            lease_until=until, now=self.now, host_id=self.host, instance_id='b'*32))

    def test_takeover_requires_expiry_or_release(self):
        self.assertFalse(may_takeover(lease_until=self.now+timedelta(seconds=1), now=self.now, state='active'))
        self.assertTrue(may_takeover(lease_until=self.now, now=self.now, state='active'))
        self.assertTrue(may_takeover(lease_until=self.now+timedelta(minutes=1), now=self.now, state='released'))

    def test_observation_key_is_deterministic_and_validated(self):
        a = observation_key('host_agent_stale', self.host, 3, '2026-12-07T10:00:00Z')
        b = observation_key('host_agent_stale', self.host, 3, '2026-12-07T10:00:00Z')
        self.assertEqual(a, b)
        with self.assertRaises(ValueError): observation_key('worker_killed', self.host, 3, 'x')
        with self.assertRaises(ValueError): observation_key('host_agent_stale', self.host, 0, 'x')


if __name__ == '__main__':
    unittest.main()
