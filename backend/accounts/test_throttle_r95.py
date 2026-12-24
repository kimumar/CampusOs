from datetime import timedelta
from django.db import close_old_connections, connection
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from .models import AuthThrottleBucketR95
from .throttle_store_r95 import reserve, reserve_sliding, release, prune, ThrottleUnavailable
from unittest.mock import patch


class AuthThrottleR95Tests(TestCase):
    def test_fixed_window_only_proven_success_releases(self):
        now=timezone.now().timestamp()
        allowed,key,_=reserve('password-fixture',now,3600,2); self.assertTrue(allowed)
        self.assertTrue(reserve('password-fixture',now,3600,2)[0])
        self.assertFalse(reserve('password-fixture',now,3600,2)[0])
        release(key)
        self.assertTrue(reserve('password-fixture',now,3600,2)[0])
        self.assertFalse(reserve('password-fixture',now,3600,2)[0])
    def test_rolling_boundary_no_double_burst(self):
        now=timezone.now().timestamp()
        self.assertTrue(reserve_sliding('fixture',now,60,2)[0])
        self.assertTrue(reserve_sliding('fixture',now+1,60,2)[0])
        self.assertFalse(reserve_sliding('fixture',now+59,60,2)[0])
        self.assertTrue(reserve_sliding('fixture',now+60,60,2)[0])
        self.assertTrue(reserve_sliding('other-lane',now+60,60,2)[0])
    def test_cleanup_only_expired(self):
        now=timezone.now()
        AuthThrottleBucketR95.objects.create(key='a'*64,expires_at=now-timedelta(seconds=1))
        AuthThrottleBucketR95.objects.create(key='b'*64,expires_at=now+timedelta(hours=1))
        self.assertEqual(prune(1),1)
        self.assertTrue(AuthThrottleBucketR95.objects.filter(pk='b'*64).exists())
    def test_db_failure_denies(self):
        from django.db import OperationalError
        with patch.object(AuthThrottleBucketR95.objects,'get_or_create',side_effect=OperationalError('unavailable')):
            with self.assertRaises(ThrottleUnavailable): reserve('fixture',timezone.now().timestamp(),60,2)


class AuthThrottleConcurrencyR95(TransactionTestCase):
    def test_shared_postgresql_rolling_limit(self):
        if connection.vendor != 'postgresql': self.skipTest('Requires actual PostgreSQL row locking')
        from concurrent.futures import ThreadPoolExecutor
        now=timezone.now().timestamp()
        def attempt(_):
            close_old_connections()
            try: return reserve_sliding('parallel-fixture',now,3600,4)[0]
            finally: close_old_connections()
        with ThreadPoolExecutor(max_workers=8) as pool:
            accepted=list(pool.map(attempt,range(16)))
        self.assertEqual(sum(accepted),4)
