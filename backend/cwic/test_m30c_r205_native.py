"""Actual ORM acceptance, synthetic users only. PostgreSQL lock tests must not skip."""
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier, Event
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.conf import settings
from django.core.exceptions import ValidationError
from .account_changes055g import change_account
from django.db import close_old_connections, transaction
from django.test import TransactionTestCase, skipUnlessDBFeature
from accounts.models import AIQuotaBucketM25B, AcademicUsageM24
from .ai_quota_m25b import (reserve_core, core_status, CoreQuotaExceeded, QuotaReplay,
                            QuotaStateError, CORE_LEGACY_FEATURE, _legacy_core_operation)
from .ai_quota_rules_m25b import windows

class CoreQuotaM30C(TransactionTestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user(email='m30c-a@example.test',email_verified=True)
        self.other=get_user_model().objects.create_user(email='m30c-b@example.test',email_verified=True)
        self.now=datetime(2026,12,31,22,59,59,tzinfo=timezone.utc)
    def reserve(self, user=None, key=None, now=None):
        return reserve_core(user or self.user, request_id=key or str(uuid.uuid4()), now=now or self.now)
    def test_caps_and_overlapping_grants_keep_used(self):
        u=self.user; U=get_user_model(); key=str(uuid.uuid4())
        self.reserve(key=key)
        for _ in range(29):self.reserve()
        with self.assertRaises(CoreQuotaExceeded):self.reserve()
        grant={'google_paid_until':self.now+timedelta(seconds=1),'complimentary_until':self.now+timedelta(days=1)}
        if settings.CW_TRUST_ENABLED:
            with self.assertRaises(ValidationError):
                U.objects.filter(pk=u.pk).update(**grant)
        change_account(u.pk,grant)
        self.assertEqual(core_status(u,self.now)['limit'],150)
        with self.assertRaises(QuotaReplay):self.reserve(key=key)
        for _ in range(120):self.reserve()
        with self.assertRaises(CoreQuotaExceeded):self.reserve()
        change_account(u.pk,{'google_paid_until':None,'complimentary_until':None})
        self.assertEqual(core_status(u,self.now)['used'],150)
        self.assertEqual(core_status(u,self.now)['remaining'],0)
        change_account(u.pk,{'complimentary_lifetime':True})
        self.assertEqual(core_status(u,self.now)['remaining'],0)
        self.assertEqual(self.reserve(self.other,key=key)['used'],1)
    def test_reset_replay_future_clock(self):
        key=str(uuid.uuid4());self.reserve(key=key);after=self.now+timedelta(seconds=1)
        self.assertEqual(core_status(self.user,after)['used'],0)
        with self.assertRaises(QuotaReplay):self.reserve(key=key,now=after)
        self.assertEqual(self.reserve(now=after)['used'],1)
        with self.assertRaises(QuotaStateError):self.reserve()
        with self.assertRaises(QuotaStateError):core_status(self.user,self.now)
    def test_legacy_high_water_and_ambiguity(self):
        day=windows(self.now)['day'];row=AcademicUsageM24.objects.create(user=self.user,feature=CORE_LEGACY_FEATURE,window_start=day,operation=_legacy_core_operation(day),amount=29)
        self.assertEqual(self.reserve()['used'],30);row.refresh_from_db();self.assertEqual(row.amount,30)
        with self.assertRaises(CoreQuotaExceeded):self.reserve()
        extra=AcademicUsageM24.objects.create(user=self.user,feature=CORE_LEGACY_FEATURE,window_start=day,operation='f'*64,amount=1)
        with self.assertRaises(QuotaStateError):core_status(self.user,self.now)
        with self.assertRaises(QuotaStateError):self.reserve()
        self.assertTrue(AcademicUsageM24.objects.filter(pk=extra.pk).exists())
        self.assertEqual(AIQuotaBucketM25B.objects.get(user=self.user,kind='core_daily').used,30)
    def test_duplicate_receipt_state_denies_without_mutation(self):
        self.reserve();row=AIQuotaBucketM25B.objects.get(user=self.user,kind='core_daily')
        row.request_hashes*=2;row.used=2;row.save(update_fields=['used','request_hashes'])
        with self.assertRaises(QuotaStateError):self.reserve()
        row.refresh_from_db();self.assertEqual(row.used,2)
    @skipUnlessDBFeature('has_select_for_update')
    def test_parallel_distinct_requests_at_cap(self):
        for _ in range(29):self.reserve()
        account=self.user.pk;barrier=Barrier(2)
        def attempt(i):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                try:reserve_core(account,request_id=str(uuid.uuid4()),now=self.now);return 'accepted'
                except CoreQuotaExceeded:return 'denied'
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(attempt,(1,2)))
        self.assertEqual(sorted(results),['accepted','denied']);self.assertEqual(core_status(account,self.now)['used'],30)
    @skipUnlessDBFeature('has_select_for_update')
    def test_clock_sample_occurs_after_competing_account_lock(self):
        account=self.user.pk;ready=Event();release=Event();attempted=Event();clock_calls=[]
        before=self.now;after=before+timedelta(seconds=1)
        from . import ai_quota_m25b as quota
        original=quota._locked_user
        def instrumented(u):attempted.set();return original(u)
        def clock():clock_calls.append(release.is_set());return after if release.is_set() else before
        def holder():
            close_old_connections()
            try:
                with transaction.atomic():
                    get_user_model().objects.select_for_update().get(pk=account);ready.set()
                    if not release.wait(10):raise RuntimeError('test release timeout')
            finally:close_old_connections()
        def writer():
            close_old_connections()
            try:return reserve_core(account,request_id=str(uuid.uuid4()))
            finally:close_old_connections()
        # Patch quota's clock adapter only, not Django's global timezone.now.
        def sampled(n=None):return clock() if n is None else n
        with patch.object(quota,'_locked_user',side_effect=instrumented),patch.object(quota,'_now',side_effect=sampled):
            with ThreadPoolExecutor(max_workers=2) as pool:
                first=pool.submit(holder)
                try:
                    self.assertTrue(ready.wait(10));second=pool.submit(writer);self.assertTrue(attempted.wait(10))
                    self.assertFalse(clock_calls)
                finally:release.set()
                first.result(timeout=10);self.assertEqual(second.result(timeout=10)['reset_date'],'2027-01-02')
        self.assertEqual(clock_calls,[True]);self.assertEqual(core_status(account,after)['used'],1)

from accounts import test_sponsorship_m05_runtime as sponsorship_fixtures
class FundedSponsorCoreM30C(sponsorship_fixtures.SponsorshipRuntimeM05):
    @patch('accounts.sponsorship_m05.enabled',return_value=True)
    def test_funded_sponsorship_withdrawal_retains_shared_usage(self,_):
        from accounts.sponsorship_m05 import fund,allocate,revoke_seat
        from django.utils import timezone as server_clock
        agreement=fund(self.owner,self.agreement.pk,self.line.pk,self.bank)
        seat=allocate(self.owner,agreement.pk,self.student.pk)
        now=server_clock.now();account=self.student.pk
        self.assertEqual(core_status(account,now)['limit'],150)
        for _ in range(31):reserve_core(account,request_id=str(uuid.uuid4()),now=now)
        revoke_seat(self.owner,seat.pk)
        state=core_status(account,now)
        self.assertEqual((state['limit'],state['used'],state['remaining']),(30,31,0))
        with self.assertRaises(CoreQuotaExceeded):reserve_core(account,request_id=str(uuid.uuid4()),now=now)
