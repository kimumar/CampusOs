"""Native reservation/reconciliation acceptance; no model or network calls."""
from datetime import datetime,timedelta,timezone
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch
import uuid
from django.db import connection,close_old_connections,transaction
from django.test import TransactionTestCase
from accounts.models import AIQuotaBucketM25B
from cwic.ai_quota_m25b import QuotaStateError,QuotaReplay,GenerationQuotaExceeded,generation_status
from cwic.ai_quota_rules_m25b import windows
from cwic.inference_budget_r158 import reserve_student_inference
from cwic.test_m25b_r164_native import M25BQuotaNativeR164 as Fixtures

class GenerationM31A(TransactionTestCase):
    setUp=Fixtures.setUp
    reserve_gen=Fixtures.reserve_gen
    def test_free_monthly_and_paid_transition(self):
        from django.test import override_settings
        with override_settings(CW_FREE_PROMO_INFERENCE_ENABLED=True):
            for i in range(4):
                with self.assertRaises(PermissionError):self.reserve_gen(self.free,'free_promo',now=self.now+timedelta(days=i))
            self.assertFalse(AIQuotaBucketM25B.objects.filter(user=self.free,kind__in=['generation_daily','generation_monthly']).exists())
            self.free_state.update(paid_access=True,state='paid')
            result=self.reserve_gen(self.free,'paid_academic',now=self.now+timedelta(days=3));self.assertEqual(result['monthly_remaining'],199)
    def test_orphan_and_future_state(self):
        self.reserve_gen(self.plus,'paid_academic');month=windows(self.now)['month']
        AIQuotaBucketM25B.objects.filter(user=self.plus,kind='generation_monthly',window_start=month).update(used=0,request_hashes=[])
        with self.assertRaises(QuotaStateError):generation_status(self.plus,self.now)
        with self.assertRaises(QuotaStateError):self.reserve_gen(self.plus,'paid_academic')
        self.assertEqual(AIQuotaBucketM25B.objects.get(user=self.plus,kind='generation_daily').used,1)
        with self.assertRaises(QuotaStateError):generation_status(self.plus,self.now-timedelta(days=1))
    def test_precommit_reversal_and_committed_attempt_retention(self):
        key=str(uuid.uuid4());policy={'per_minute':3,'per_day':30}
        with patch('accounts.throttle_store_r95.reserve_sliding',return_value=(True,None,1)),patch('cwic.career_ai_r139.paid_demand_locked'),patch('cwic.inference_budget_r158._reserve_global_locked'):
            def reject():raise ValueError('synthetic rejected final admission')
            with self.assertRaises(ValueError):reserve_student_inference(str(self.plus.pk),policy,7200,'paid_academic',key,check=reject)
            self.assertFalse(AIQuotaBucketM25B.objects.filter(user=self.plus).exists())
            reserve_student_inference(str(self.plus.pk),policy,7200,'paid_academic',key)
            # Post-commit transport failure is not a quota refund.
            with self.assertRaises(QuotaReplay):reserve_student_inference(str(self.plus.pk),policy,7200,'paid_academic',key)
            self.assertEqual(AIQuotaBucketM25B.objects.get(user=self.plus,kind='generation_daily').used,1)
            self.assertEqual(AIQuotaBucketM25B.objects.get(user=self.plus,kind='generation_monthly').used,1)
    @skipUnless(connection.vendor=='postgresql','Actual row-lock acceptance requires PostgreSQL')
    def test_parallel_same_key(self):
        key=str(uuid.uuid4());barrier=Barrier(2)
        def run(_):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                try:self.reserve_gen(self.plus,'paid_academic',request_id=key);return 'accepted'
                except QuotaReplay:return 'replay'
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:self.assertEqual(sorted(pool.map(run,range(2))),['accepted','replay'])
        self.assertEqual(generation_status(self.plus,self.now)['daily_used'],1)

from accounts import test_sponsorship_m05_runtime as sponsor_fixtures
class FundedGenerationM31A(sponsor_fixtures.SponsorshipRuntimeM05):
    @patch('accounts.sponsorship_m05.enabled',return_value=True)
    def test_funded_then_lifetime_keeps_generation_usage(self,_):
        from accounts.sponsorship_m05 import fund,allocate,revoke_seat
        from django.contrib.auth import get_user_model
        from django.utils import timezone as server_clock
        from cwic.ai_quota_m25b import reserve_generation_locked
        agreement=fund(self.owner,self.agreement.pk,self.line.pk,self.bank)
        seat=allocate(self.owner,agreement.pk,self.student.pk)
        account=self.student.pk;now=server_clock.now();User=get_user_model()
        def reserve():
            with transaction.atomic():return reserve_generation_locked(User.objects.select_for_update().get(pk=account),'paid_academic',str(uuid.uuid4()),now)
        self.assertEqual(reserve()['daily_remaining'],9)
        revoke_seat(self.owner,seat.pk)
        with self.assertRaises(PermissionError):reserve()
        User.objects.filter(pk=account).update(complimentary_lifetime=True)
        self.assertEqual(reserve()['daily_remaining'],8)
        self.assertEqual(generation_status(account,now)['monthly_used'],2)
