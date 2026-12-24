"""Execute existing generation accounting against a synthetic serialized store.
ORM rollback and cross-process locks remain native acceptance, not simulated passes.
"""
from datetime import datetime,timedelta,timezone
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace
from contextlib import nullcontext
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import uuid
from scripts import test_m30b_r203 as historic
from scripts.test_m30c_r205 import extract
from cwic.ai_quota_rules_m25b import windows,request_hash

class GenerationAccounting(TestCase):
    def setUp(self):
        self.h=historic.SharedQuotaSourceExecution();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.h.now=datetime(2027,1,1,9,tzinfo=timezone.utc)
        self.h.lifetime.update(('a','b'))
    def reserve(self,key=None,account='a'):
        return self.h.reserve(account,key or str(uuid.uuid4()),'generation')
    def rows(self,kind):
        p=windows(self.h.now);return self.h.rows['a',kind,p['day' if kind=='generation_daily' else 'month']]
    def test_free_day_and_month(self):
        self.h.lifetime.discard('a')
        for i in range(4):
            with self.assertRaises(PermissionError):self.reserve()
            self.h.now+=timedelta(days=1)
        self.assertEqual(self.h.rows,{})
    def test_plus_day_and_month(self):
        self.h.lifetime.add('a')
        for i in range(20):
            for j in range(10):self.assertEqual(self.reserve()['monthly_remaining'],199-i*10-j)
            with self.assertRaises(self.h.env['GenerationQuotaExceeded']):self.reserve()
            self.h.now+=timedelta(days=1)
        with self.assertRaises(self.h.env['GenerationQuotaExceeded']):self.reserve()
        self.assertEqual(self.rows('generation_monthly').used,200)
    def test_future_day_or_month_denied(self):
        self.reserve();self.h.now-=timedelta(days=1)
        with self.assertRaises(self.h.env['QuotaStateError']):self.reserve()
        self.assertEqual(self.reserve(account='b')['monthly_remaining'],199)
    def test_duplicate_monthly_or_daily_denied(self):
        self.reserve();m=self.rows('generation_monthly');m.request_hashes*=2;m.used=2
        with self.assertRaises(self.h.env['QuotaStateError']):self.reserve()
        self.assertEqual(m.used,2)
        m.request_hashes=m.request_hashes[:1];m.used=1
        d=self.rows('generation_daily');d.request_hashes*=2;d.used=2
        with self.assertRaises(self.h.env['QuotaStateError']):self.reserve()
    def test_orphan_daily_denied_even_with_different_key(self):
        self.reserve();m=self.rows('generation_monthly');m.request_hashes=[];m.used=0
        with self.assertRaises(self.h.env['QuotaStateError']):self.reserve()
        self.assertEqual(self.rows('generation_daily').used,1)
    def test_missing_recent_daily_counterpart_denied(self):
        self.reserve();del self.h.rows['a','generation_daily',windows(self.h.now)['day']]
        with self.assertRaises(self.h.env['QuotaStateError']):self.reserve()
    def test_legitimately_pruned_daily_and_cross_month_replay(self):
        key=str(uuid.uuid4());self.reserve(key)
        self.h.now+=timedelta(days=4)
        del self.h.rows['a','generation_daily',windows(self.h.now-timedelta(days=4))['day']]
        with self.assertRaises(self.h.env['QuotaReplay']):self.reserve(key)
        self.h.now=datetime(2027,2,1,0,tzinfo=timezone.utc)
        with self.assertRaises(self.h.env['QuotaReplay']):self.reserve(key)
        self.assertEqual(self.reserve()['monthly_remaining'],199)
    def test_same_key_concurrent_and_account_isolation(self):
        key=str(uuid.uuid4());barrier=Barrier(2)
        def attempt(_):
            barrier.wait(timeout=5)
            try:self.reserve(key);return 'accepted'
            except self.h.env['QuotaReplay']:return 'replay'
        with ThreadPoolExecutor(max_workers=2) as pool:self.assertEqual(sorted(pool.map(attempt,range(2))),['accepted','replay'])
        self.assertEqual(self.rows('generation_monthly').used,1)
        self.assertEqual(self.reserve(key,'b')['monthly_remaining'],199)
    def test_cross_tier_shared_monthly_usage(self):
        self.reserve();self.h.lifetime.remove('a');self.h.now+=timedelta(days=1)
        with self.assertRaises(PermissionError):self.reserve()
        self.assertEqual(self.rows('generation_monthly').used,1)
        self.h.lifetime.add('a');self.assertEqual(self.reserve()['monthly_remaining'],198)
    def test_inconsistent_cross_month_receipts(self):
        self.reserve();m=self.rows('generation_monthly');self.h.now=datetime(2027,2,1,9,tzinfo=timezone.utc);self.reserve()
        n=self.rows('generation_monthly');n.request_hashes=m.request_hashes[:]
        with self.assertRaises(self.h.env['QuotaStateError']):self.reserve()
    def test_status_samples_clock_after_lock(self):
        events=[];u=object();now=self.h.now
        env=extract({'generation_status'},dict(transaction=SimpleNamespace(atomic=lambda:nullcontext()),_locked_user=lambda x:(events.append('lock'),u)[1],_now=lambda x:(events.append('clock'),now)[1],_generation_status_locked=lambda x,n:(events.append('read'),(x,n))[1]))
        self.assertEqual(env['generation_status'](u),(u,now));self.assertEqual(events,['lock','clock','read'])

    def test_atomic_admission_and_postcommit_retention_simulated(self):
        # Exercise the real orchestration with a reversible synthetic store.
        # Native PostgreSQL rollback and locks are separate acceptance tests.
        import copy,sys
        from contextlib import contextmanager
        from types import ModuleType
        h=self.h;h.lifetime.add('a');key=str(uuid.uuid4());events=[]
        @contextmanager
        def atomic(durable=False):
            self.assertTrue(durable);old=copy.deepcopy(h.rows)
            try:yield
            except BaseException:
                h.rows.clear();h.rows.update(old);events.append('rollback');raise
            else:events.append('commit')
        modules={name:ModuleType(name) for name in ['django','django.db','django.utils','django.utils.timezone','accounts.models','accounts.throttle_store_r95','cwic.ai_quota_m25b','cwic.career_ai_r139']}
        modules['django.db'].transaction=SimpleNamespace(get_autocommit=lambda:True,atomic=atomic)
        modules['django.utils'].timezone=modules['django.utils.timezone'];modules['django.utils.timezone'].now=lambda:h.now
        modules['accounts.models'].StudentUser=SimpleNamespace(objects=SimpleNamespace(select_for_update=lambda:SimpleNamespace(get=lambda **kw:h.accounts[kw['pk']])))
        modules['accounts.throttle_store_r95'].reserve_sliding=lambda *a:(True,None,1)
        for name in ('reserve_core_locked','reserve_generation_locked'):setattr(modules['cwic.ai_quota_m25b'],name,h.env[name])
        modules['cwic.career_ai_r139'].free_promo_priority_locked=lambda *a:None
        modules['cwic.career_ai_r139'].paid_demand_locked=lambda *a:None
        env=extract({'reserve_student_inference'},dict(_reserve_global_locked=lambda *a:None,__package__='cwic'),'backend/cwic/inference_budget_r158.py')
        with patch.dict(sys.modules,modules):
            def reject():raise ValueError('synthetic admission denied')
            reserve=lambda **kw:env['reserve_student_inference']('a',{'per_minute':3,'per_day':30},7200,'paid_academic',key,**kw)
            with self.assertRaises(ValueError):reserve(check=reject)
            self.assertEqual(h.rows,{})
            reserve()
            with self.assertRaises(h.env['QuotaReplay']):reserve()
            self.assertEqual(self.rows('generation_monthly').used,1)
            self.assertEqual(events,['rollback','commit','rollback'])
