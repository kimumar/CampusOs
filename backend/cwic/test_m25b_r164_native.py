"""Native Django acceptance fixtures for M25B. No real model, network or provider."""
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from django.contrib.auth import get_user_model
from django.db import close_old_connections, connection, transaction
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from accounts.models import AIQuotaBucketM25B, AcademicUsageM24
from cwic.ai_quota_m25b import (
    CORE_LEGACY_FEATURE, CoreQuotaExceeded, GenerationQuotaExceeded,
    QuotaReplay, reserve_core, reserve_generation_locked,
    core_status, generation_status, free_promo_capacity_ready,
)
from cwic.ai_quota_rules_m25b import windows, CORE_DAILY_FREE, CORE_DAILY_PLUS, FREE_PROMO_DAILY, FREE_PROMO_MONTHLY, PLUS_GENERATION_DAILY, PLUS_GENERATION_MONTHLY
from cwic.inference_budget_r158 import QuotaDenied, _reserve_global_locked, reserve_student_inference
from cwic.inference_gateway_r136 import AdmissionDenied, MODEL_SLOT_KEY, _acquire_model_slot, _release_model_slot
from cwic.models import ResourceAdmissionR119


class M25BQuotaNativeR164(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        User=get_user_model()
        self.free=User.objects.create_user('m25b-free@example.test',password='x',email_verified=True)
        self.plus=User.objects.create_user('m25b-plus@example.test',password='x',email_verified=True)
        from cwic.capacity_m27b import publish, DEFAULT
        owner=User.objects.create_superuser(email='m25b-owner@example.test')
        publish(owner,0,DEFAULT,'Synthetic current logical-only fixture')
        self.now=datetime(2026,12,1,10,0,tzinfo=ZoneInfo('Africa/Lagos'))
        self.free_state={'paid_access':False,'state':'free','features':{'academics':True}}
        self.plus_state={'paid_access':True,'state':'paid','features':{'academics':True}}
        self.decisions=patch('cwic.access056.decisions',side_effect=lambda user,now=None:self.plus_state.copy() if user.pk==self.plus.pk else self.free_state.copy())
        self.decisions.start();self.addCleanup(self.decisions.stop)
        self.eligible=patch('cwic.generation_entitlement_r99.eligible',return_value=True)
        self.eligible.start();self.addCleanup(self.eligible.stop)

    def reserve_gen(self,user,lane,now=None,request_id=None,payload=None):
        with transaction.atomic():
            locked=get_user_model().objects.select_for_update().get(pk=user.pk)
            return reserve_generation_locked(locked,lane,request_id or str(uuid.uuid4()),now or self.now,payload or {'question':'test'})

    def test_core_free_and_plus_daily_caps_and_legacy_rollback_mirror(self):
        self.assertEqual(core_status(self.free,self.now)['limit'],CORE_DAILY_FREE)
        self.assertEqual(core_status(self.plus,self.now)['limit'],CORE_DAILY_PLUS)
        for _ in range(CORE_DAILY_FREE):reserve_core(self.free,request_id=str(uuid.uuid4()),now=self.now,payload={'q':'x'})
        with self.assertRaises(CoreQuotaExceeded):reserve_core(self.free,request_id=str(uuid.uuid4()),now=self.now)
        self.assertEqual(core_status(self.free,self.now)['used'],CORE_DAILY_FREE)
        # R163 rollback code reads this exact legacy operation key.
        import hashlib
        operation=hashlib.sha256(('campus-ai-core:'+str(windows(self.now)['day'])).encode()).hexdigest()
        mirror=AcademicUsageM24.objects.get(user=self.free,feature=CORE_LEGACY_FEATURE,window_start=windows(self.now)['day'],operation=operation)
        self.assertEqual(mirror.amount,CORE_DAILY_FREE)
        for _ in range(CORE_DAILY_PLUS):reserve_core(self.plus,request_id=str(uuid.uuid4()),now=self.now,payload={'q':'x'})
        with self.assertRaises(CoreQuotaExceeded):reserve_core(self.plus,request_id=str(uuid.uuid4()),now=self.now)
        self.assertEqual(core_status(self.plus,self.now)['used'],CORE_DAILY_PLUS)

    def test_idempotency_key_replay_with_modified_payload_never_double_charges(self):
        key=str(uuid.uuid4())
        reserve_core(self.free,request_id=key,now=self.now,payload={'question':'first'})
        with self.assertRaises(QuotaReplay):reserve_core(self.free,request_id=key,now=self.now,payload={'question':'modified retry'})
        self.assertEqual(core_status(self.free,self.now)['used'],1)
        self.reserve_gen(self.plus,'paid_academic',request_id=key,payload={'question':'first'})
        with self.assertRaises(QuotaReplay):self.reserve_gen(self.plus,'paid_academic',request_id=key,payload={'question':'modified retry'})
        self.assertEqual(AIQuotaBucketM25B.objects.get(user=self.plus,kind='generation_daily',window_start=windows(self.now)['day']).used,1)

    def test_idempotency_replay_survives_lagos_day_roll_and_daily_bucket_pruning(self):
        key=str(uuid.uuid4())
        self.reserve_gen(self.plus,'paid_academic',now=self.now,request_id=key,payload={'question':'first'})
        # By day three the daily row is pruned, but the current-month receipt remains authoritative.
        with self.assertRaises(QuotaReplay):
            self.reserve_gen(self.plus,'paid_academic',now=self.now+timedelta(days=3),request_id=key,payload={'question':'modified retry'})
        self.assertEqual(AIQuotaBucketM25B.objects.get(user=self.plus,kind='generation_monthly',window_start=windows(self.now)['month']).used,1)

        core_key=str(uuid.uuid4())
        reserve_core(self.free,request_id=core_key,now=self.now,payload={'question':'first'})
        with self.assertRaises(QuotaReplay):
            reserve_core(self.free,request_id=core_key,now=self.now+timedelta(days=1),payload={'question':'modified retry'})
        self.assertEqual(core_status(self.free,self.now+timedelta(days=1))['used'],0)

    def test_generation_idempotency_survives_calendar_month_boundary(self):
        key=str(uuid.uuid4())
        last_december=datetime(2026,12,31,22,59,tzinfo=ZoneInfo('UTC'))
        first_january=datetime(2026,12,31,23,1,tzinfo=ZoneInfo('UTC'))
        self.reserve_gen(self.plus,'paid_academic',now=last_december,request_id=key,payload={'question':'before reset'})
        with self.assertRaises(QuotaReplay):
            self.reserve_gen(self.plus,'paid_academic',now=first_january,request_id=key,payload={'question':'retry after reset'})
        self.assertEqual(AIQuotaBucketM25B.objects.get(user=self.plus,kind='generation_monthly',window_start=windows(last_december)['month']).used,1)
        self.assertFalse(AIQuotaBucketM25B.objects.filter(user=self.plus,kind='generation_monthly',window_start=windows(first_january)['month']).exists())

    def test_model_slot_lease_is_shared_and_stale_release_safe(self):
        token=_acquire_model_slot()
        row=ResourceAdmissionR119.objects.get(pk=MODEL_SLOT_KEY)
        self.assertGreater(row.window,int(timezone.now().timestamp()))
        self.assertEqual(row.reserved_bytes,token)
        with self.assertRaises(AdmissionDenied):_acquire_model_slot()
        row.window=int(timezone.now().timestamp())-1
        row.save(update_fields=['window'])
        next_token=_acquire_model_slot()
        self.assertNotEqual(token,next_token)
        _release_model_slot(token)
        row.refresh_from_db()
        self.assertEqual(row.reserved_bytes,next_token)
        _release_model_slot(next_token)
        row.refresh_from_db()
        self.assertEqual((row.window,row.reserved_bytes),(0,0))

    @override_settings(CW_FREE_PROMO_INFERENCE_ENABLED=True)
    def test_free_promotional_generation_is_disabled(self):
        for day in range(4):
            with self.assertRaises(PermissionError):self.reserve_gen(self.free,'free_promo',now=self.now+timedelta(days=day))
        self.assertFalse(AIQuotaBucketM25B.objects.filter(user=self.free,kind__in=['generation_daily','generation_monthly']).exists())
        self.assertEqual((FREE_PROMO_DAILY,FREE_PROMO_MONTHLY),(0,0))

    def test_plus_daily_and_monthly_generation_caps(self):
        for _ in range(PLUS_GENERATION_DAILY):self.reserve_gen(self.plus,'paid_academic')
        with self.assertRaises(GenerationQuotaExceeded):self.reserve_gen(self.plus,'paid_academic')
        for day in range(1,20):
            current=self.now+timedelta(days=day)
            for _ in range(PLUS_GENERATION_DAILY):self.reserve_gen(self.plus,'paid_academic',now=current)
        with self.assertRaises(GenerationQuotaExceeded):self.reserve_gen(self.plus,'paid_academic',now=self.now+timedelta(days=20))
        month=AIQuotaBucketM25B.objects.get(user=self.plus,kind='generation_monthly',window_start=windows(self.now)['month'])
        self.assertEqual(month.used,PLUS_GENERATION_MONTHLY)

    @override_settings(CW_FREE_PROMO_INFERENCE_ENABLED=False)
    def test_free_promo_is_disabled_by_default_and_courtesy_trial_not_eligible(self):
        with self.assertRaises(PermissionError):self.reserve_gen(self.free,'free_promo')
        with patch('cwic.access056.decisions',return_value={'paid_access':False,'state':'trial','features':{'academics':True}}):
            with override_settings(CW_FREE_PROMO_INFERENCE_ENABLED=True):
                with self.assertRaises(PermissionError):self.reserve_gen(self.free,'free_promo')
        with patch('cwic.access056.decisions',return_value={'paid_access':False,'state':'complimentary','features':{'academics':True}}):
            with override_settings(CW_FREE_PROMO_INFERENCE_ENABLED=True):
                with self.assertRaises(PermissionError):self.reserve_gen(self.free,'free_promo')

    def test_lagos_daily_and_calendar_month_boundaries_no_banking(self):
        before=datetime(2026,12,11,22,59,tzinfo=ZoneInfo('UTC'))
        after=datetime(2026,12,11,23,1,tzinfo=ZoneInfo('UTC'))
        self.assertNotEqual(windows(before)['day'],windows(after)['day'])
        month_before=datetime(2026,12,31,22,59,tzinfo=ZoneInfo('UTC'))
        month_after=datetime(2026,12,31,23,1,tzinfo=ZoneInfo('UTC'))
        self.assertNotEqual(windows(month_before)['month'],windows(month_after)['month'])
        reserve_core(self.free,request_id=str(uuid.uuid4()),now=before)
        self.assertEqual(core_status(self.free,after)['used'],0)

    def test_free_promo_readiness_requires_owner_gate_measured_spare_and_quiet_period(self):
        policy={'model':'local-model','per_minute':3,'per_day':30}
        with override_settings(CW_FREE_PROMO_INFERENCE_ENABLED=False), \
             patch('cwic.model_policy_r99.configured_policy') as configured, \
             patch('cwic.inference_budget_r158.capacity') as measured:
            self.assertFalse(free_promo_capacity_ready())
            configured.assert_not_called();measured.assert_not_called()
        with override_settings(CW_FREE_PROMO_INFERENCE_ENABLED=True), \
             patch('cwic.model_policy_r99.configured_policy',return_value=policy), \
             patch('cwic.inference_budget_r158.capacity',return_value=(1199,'reviewed')), \
             patch('cwic.career_ai_r139._quiet'):
            self.assertFalse(free_promo_capacity_ready())
        with override_settings(CW_FREE_PROMO_INFERENCE_ENABLED=True), \
             patch('cwic.model_policy_r99.configured_policy',return_value=policy), \
             patch('cwic.inference_budget_r158.capacity',return_value=(1200,'reviewed')), \
             patch('cwic.career_ai_r139._quiet'):
            self.assertFalse(free_promo_capacity_ready())
        with override_settings(CW_FREE_PROMO_INFERENCE_ENABLED=True), \
             patch('cwic.model_policy_r99.configured_policy',return_value=policy), \
             patch('cwic.inference_budget_r158.capacity',return_value=(7200,'reviewed')), \
             patch('cwic.career_ai_r139._quiet',side_effect=ValueError('recent paid demand')):
            self.assertFalse(free_promo_capacity_ready())

    @override_settings(CW_FREE_PROMO_INFERENCE_ENABLED=True)
    def test_free_promo_yields_to_recent_plus_demand_and_rolls_back_quota(self):
        current=timezone.now()
        from cwic.career_ai_r139 import paid_demand
        with patch('django.utils.timezone.now',return_value=current):
            paid_demand()
            with patch('accounts.throttle_store_r95.reserve_sliding',return_value=(True,None,1)), \
                 patch('cwic.inference_budget_r158._reserve_global_locked') as global_reserve:
                with self.assertRaises(PermissionError):
                    reserve_student_inference(str(self.free.pk),{'per_minute':3,'per_day':30},7200,'free_promo',str(uuid.uuid4()),{'question':'promo'})
                global_reserve.assert_not_called()
        self.assertEqual(core_status(self.free,current)['used'],0)
        self.assertFalse(AIQuotaBucketM25B.objects.filter(user=self.free,kind__in=['generation_daily','generation_monthly']).exists())

    def test_global_compute_lanes_are_bounded_and_plus_can_borrow_unused_optional_share(self):
        current=timezone.now()
        def reserve(lane):
            with transaction.atomic():_reserve_global_locked(7200,lane)
        with patch('django.utils.timezone.now',return_value=current):
            with self.assertRaises(QuotaDenied):reserve('free_promo')
            for _ in range(6):reserve('career_discovery')
            with self.assertRaises(QuotaDenied):reserve('career_discovery')
            for _ in range(54):reserve('paid_academic')
            with self.assertRaises(QuotaDenied):reserve('paid_academic')
        master=ResourceAdmissionR119.objects.get(pk='private-model-compute-r158')
        self.assertEqual(master.reserved_bytes,7200)
        paid=ResourceAdmissionR119.objects.get(pk='private-model-compute-r158:paid')
        free=ResourceAdmissionR119.objects.get(pk='private-model-compute-r158:free-promo')
        discovery=ResourceAdmissionR119.objects.get(pk='private-model-compute-r158:discovery')
        self.assertEqual((paid.reserved_bytes,free.reserved_bytes,discovery.reserved_bytes),(6480,0,720))

    def test_plus_can_use_idle_optional_share_but_optional_lanes_cannot_borrow_plus_capacity(self):
        current=timezone.now()
        def reserve(lane):
            with transaction.atomic():_reserve_global_locked(7200,lane)
        with patch('django.utils.timezone.now',return_value=current):
            for _ in range(60):reserve('paid_academic')
            with self.assertRaises(QuotaDenied):reserve('free_promo')
            with self.assertRaises(QuotaDenied):reserve('career_discovery')
        master=ResourceAdmissionR119.objects.get(pk='private-model-compute-r158')
        self.assertEqual(master.reserved_bytes,7200)

    def test_student_generation_reserves_core_and_generation_as_one_request(self):
        request_id=str(uuid.uuid4())
        current=timezone.now()
        with patch('django.utils.timezone.now',return_value=current), \
             patch('accounts.throttle_store_r95.reserve_sliding',return_value=(True,None,1)), \
             patch('cwic.inference_budget_r158._reserve_global_locked'), \
             patch('cwic.career_ai_r139.paid_demand_locked'):
            reserve_student_inference(str(self.plus.pk),{'per_minute':3,'per_day':30},7200,'paid_academic',request_id,{'question':'combined'})
        self.assertEqual(core_status(self.plus,current)['used'],1)
        daily=AIQuotaBucketM25B.objects.get(user=self.plus,kind='generation_daily',window_start=windows(current)['day'])
        monthly=AIQuotaBucketM25B.objects.get(user=self.plus,kind='generation_monthly',window_start=windows(current)['month'])
        self.assertEqual((daily.used,monthly.used),(1,1))
        with patch('accounts.throttle_store_r95.reserve_sliding',return_value=(True,None,1)), \
             patch('cwic.inference_budget_r158._reserve_global_locked'), \
             patch('cwic.career_ai_r139.paid_demand_locked'):
            with self.assertRaises(QuotaReplay):
                reserve_student_inference(str(self.plus.pk),{'per_minute':3,'per_day':30},7200,'paid_academic',request_id,{'question':'modified retry'})
        self.assertEqual(core_status(self.plus,current)['used'],1)

    def test_student_inference_uses_shared_marker_before_global_lane_lock(self):
        events=[]
        current=timezone.now()
        with patch('django.utils.timezone.now',return_value=current), \
             patch('accounts.throttle_store_r95.reserve_sliding',return_value=(True,None,1)), \
             patch('cwic.career_ai_r139.paid_demand_locked',side_effect=lambda now=None:events.append('paid-demand-marker')), \
             patch('cwic.inference_budget_r158._reserve_global_locked',side_effect=lambda safe,lane:events.append('global-lane-budget')):
            reserve_student_inference(str(self.plus.pk),{'per_minute':3,'per_day':30},7200,'paid_academic',str(uuid.uuid4()),{'question':'lock-order'})
        self.assertEqual(events,['paid-demand-marker','global-lane-budget'])

    def test_generation_quota_failure_rolls_back_core_quota_atomically(self):
        for _ in range(PLUS_GENERATION_DAILY):self.reserve_gen(self.plus,'paid_academic')
        from django.conf import settings
        from django.db import transaction
        with patch('django.utils.timezone.now',return_value=self.now), \
             patch('accounts.throttle_store_r95.reserve_sliding',return_value=(True,None,1)), \
             patch('cwic.inference_budget_r158._reserve_global_locked'), \
             patch('cwic.career_ai_r139.paid_demand_locked'):
            with self.assertRaises(GenerationQuotaExceeded):
                reserve_student_inference(str(self.plus.pk),{'per_minute':3,'per_day':30},7200,'paid_academic',str(uuid.uuid4()),{'question':'blocked'})
        self.assertEqual(core_status(self.plus,self.now)['used'],0)

    def test_global_capacity_denial_rolls_back_core_and_generation_reservations(self):
        with patch('django.utils.timezone.now',return_value=self.now), \
             patch('accounts.throttle_store_r95.reserve_sliding',return_value=(True,None,1)), \
             patch('cwic.inference_budget_r158._reserve_global_locked',side_effect=QuotaDenied(60)), \
             patch('cwic.career_ai_r139.paid_demand_locked'):
            with self.assertRaises(QuotaDenied):
                reserve_student_inference(str(self.plus.pk),{'per_minute':3,'per_day':30},7200,'paid_academic',str(uuid.uuid4()),{'question':'no capacity'})
        self.assertEqual(core_status(self.plus,self.now)['used'],0)
        self.assertFalse(AIQuotaBucketM25B.objects.filter(user=self.plus,kind__in=['generation_daily','generation_monthly']).exists())

    @unittest.skipUnless(connection.vendor=='postgresql','Cross-process lease acceptance requires PostgreSQL.')
    def test_two_processes_cannot_acquire_the_single_model_slot(self):
        barrier=Barrier(2)
        def attempt():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                try:return _acquire_model_slot()
                except AdmissionDenied:return None
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            tokens=list(pool.map(lambda _:attempt(),range(2)))
        acquired=[token for token in tokens if token is not None]
        self.assertEqual(len(acquired),1)
        _release_model_slot(acquired[0])

    @unittest.skipUnless(connection.vendor=='postgresql','Row-lock concurrency acceptance requires PostgreSQL.')
    def test_two_concurrent_requests_cannot_both_take_last_generation_slot(self):
        self.now=timezone.now()
        for _ in range(PLUS_GENERATION_DAILY-1):self.reserve_gen(self.plus,'paid_academic',now=self.now)
        barrier=Barrier(2)
        def attempt():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                with patch('accounts.throttle_store_r95.reserve_sliding',return_value=(True,None,1)), \
                     patch('cwic.inference_budget_r158._reserve_global_locked'), \
                     patch('cwic.career_ai_r139.paid_demand_locked'):
                    reserve_student_inference(str(self.plus.pk),{'per_minute':3,'per_day':30},7200,'paid_academic',str(uuid.uuid4()),{'question':'race'})
                return 'accepted'
            except GenerationQuotaExceeded:return 'denied'
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(lambda _:attempt(),range(2)))
        self.assertEqual(sorted(outcomes),['accepted','denied'])
        row=AIQuotaBucketM25B.objects.get(user=self.plus,kind='generation_daily',window_start=windows(timezone.now())['day'])
        self.assertEqual(row.used,PLUS_GENERATION_DAILY)
