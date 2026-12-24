"""Actual allocation/priority source execution with synthetic lock and ledger fixtures."""
import sys,unittest
from datetime import datetime,timedelta,timezone
from types import ModuleType,SimpleNamespace
from unittest.mock import patch
from pathlib import Path
from cwic import inference_budget_r158 as budget, career_ai_r139 as career
from cwic.capacity_m27b import GATE
from scripts.test_m30c_r205 import extract

class Residual(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,31,23,59,59,tzinfo=timezone.utc);self.rows={};self.events=[];self.advance=None
        modules={n:ModuleType(n) for n in ('django.utils','django.db','cwic.resource_admission_r119')}
        modules['django.utils'].timezone=SimpleNamespace(now=lambda:self.now)
        modules['django.db'].transaction=SimpleNamespace(get_autocommit=lambda:False)
        def lock(k):
            self.events.append(k)
            if self.advance==k:self.now+=timedelta(seconds=2);self.advance=None
            return self.rows.setdefault(k,SimpleNamespace(window=0,reserved_bytes=0,save=lambda **kw:None))
        modules['cwic.resource_admission_r119'].lock=lock
        self.lock=lock;self.enterContext(patch.dict(sys.modules,modules))
    def test_residual_exhaustion_plus_borrows(self):
        with self.assertRaises(budget.QuotaDenied):budget._reserve_global_locked(1200,'free_promo')
        status=budget.residual_status(1200,records=self.rows)
        self.assertEqual((status['residual_max_seconds'],status['residual_used_seconds'],status['residual_remaining_seconds']),(0,0,0))
        for _ in range(10):budget._reserve_global_locked(1200,'paid_academic')
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,1200)
        with self.assertRaises(budget.QuotaDenied):budget._reserve_global_locked(1200,'paid_academic')
    def test_master_exhaustion_and_reduced_cap_never_erase(self):
        for _ in range(10):budget._reserve_global_locked(1200,'paid_academic')
        self.assertEqual(budget.residual_status(1200,records=self.rows)['residual_remaining_seconds'],0)
        status=budget.residual_status(600,records=self.rows)
        self.assertEqual(status['total_reserved_seconds'],1200);self.assertEqual(status['residual_remaining_seconds'],0)
    def test_new_utc_day_sample_after_final_lane_lock(self):
        budget._reserve_global_locked(1200,'paid_academic');old=self.rows[budget.GLOBAL_KEY].window
        self.events.clear();self.advance=budget.GLOBAL_LANE_KEYS['career_discovery']
        budget._reserve_global_locked(1200,'paid_academic')
        self.assertEqual(self.events,[GATE,budget.GLOBAL_KEY,*budget.GLOBAL_LANE_KEYS.values()]);self.assertEqual(self.rows[budget.GLOBAL_KEY].window,old+1);self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
    def test_invalid_master_and_future_state(self):
        budget._reserve_global_locked(1200,'paid_academic');master=self.rows[budget.GLOBAL_KEY];master.reserved_bytes=0
        with self.assertRaises(ValueError):budget.residual_status(1200,records=self.rows)
        with self.assertRaises(ValueError):budget._reserve_global_locked(1200,'paid_academic')
        master.reserved_bytes=120;master.window+=1
        with self.assertRaises(ValueError):budget.residual_status(1200,records=self.rows)
    def test_paid_marker_uses_fresh_locked_time_and_denies_free(self):
        previous=self.now;self.advance=career.PAID_DEMAND;career.paid_demand_locked(previous)
        self.assertEqual(self.rows[career.PAID_DEMAND].window,int(self.now.timestamp()))
        with self.assertRaises(ValueError):career.free_promo_priority_locked(previous)
        self.now+=timedelta(seconds=120);self.assertTrue(career.free_promo_priority_locked(previous))
    def test_priority_and_rollback_clock(self):
        career.paid_demand_locked();self.now-=timedelta(seconds=1)
        with self.assertRaises(ValueError):career.paid_demand_locked()
        with self.assertRaises(ValueError):career.free_promo_priority_locked()
    def test_advisory_readiness_distinguishes_inflight_from_new(self):
        env=extract({'free_promo_capacity_ready'},dict(free_promo_runtime_enabled=lambda:True))
        self.assertFalse(env['free_promo_capacity_ready']());self.assertFalse(env['free_promo_capacity_ready'](require_remaining=False))
        with self.assertRaises(budget.QuotaDenied):budget._reserve_global_locked(1200,'free_promo')
    def test_consumer_and_owner_boundaries(self):
        root=Path(__file__).resolve().parents[1]
        chat=(root/'backend/cwic/chat_service_r161.py').read_text();self.assertIn('if not initial_paid',chat);self.assertIn("generation_owner(u,'chat') is None",chat)
        view=(root/'backend/accounts/capacity_views_m27b.py').read_text();self.assertIn('is_active=True,is_staff=True,is_superuser=True',view);self.assertLess(view.index('response=render'),view.rindex('if not current_owner()'))
        src=(root/'backend/cwic/inference_budget_r158.py').read_text();self.assertIn("_write_global_locked(safe,'free_promo',master,rows,day)",src)
