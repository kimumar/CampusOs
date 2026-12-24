"""M30C portable execution of actual quota functions with synthetic storage.
No Django ORM, device or PostgreSQL behavior claimed here.
"""
import ast
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
import hashlib
import uuid
from cwic import ai_quota_rules_m25b as rules
from scripts import test_m30b_r203 as historical

ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,31,22,59,59,tzinfo=timezone.utc)

def extract(names, env, path='backend/cwic/ai_quota_m25b.py'):
    env.setdefault('__name__', 'cwic.ai_quota_m25b'); env.setdefault('__package__', 'cwic')
    tree=ast.parse((ROOT/path).read_text())
    exec(compile(ast.Module(body=[n for n in tree.body if getattr(n,'name',None) in names],type_ignores=[]),path,'exec'),env)
    return env

class CoreAccounting(TestCase):
    def setUp(self):
        self.h=historical.SharedQuotaSourceExecution();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.h.now=NOW
    def new(self, account='a'):
        return self.h.reserve(account,str(uuid.uuid4()))
    def test_caps_and_grant_transitions(self):
        for i in range(30):self.assertEqual(self.new()['used'],i+1)
        with self.assertRaises(self.h.env['CoreQuotaExceeded']):self.new()
        self.h.lifetime.add('a')
        for i in range(30,150):self.assertEqual(self.new()['used'],i+1)
        with self.assertRaises(self.h.env['CoreQuotaExceeded']):self.new()
        self.h.lifetime.remove('a')
        with self.assertRaises(self.h.env['CoreQuotaExceeded']):self.new()
        self.assertEqual(self.new('b')['used'],1)
        self.h.lifetime.add('a')
        with self.assertRaises(self.h.env['CoreQuotaExceeded']):self.new()
    def test_lagos_boundary_and_delayed_retry(self):
        key=str(uuid.uuid4());self.h.reserve('a',key)
        self.h.now=NOW+timedelta(seconds=1)
        with self.assertRaises(self.h.env['QuotaReplay']):self.h.reserve('a',key,payload={'changed':True})
        self.assertEqual(self.new()['used'],1)
        self.assertEqual(self.new()['reset_date'],'2027-01-02')
        self.h.now=NOW+timedelta(days=2)
        with self.assertRaises(self.h.env['QuotaReplay']):self.h.reserve('a',key)
    def test_future_bucket_denies_without_new_charge(self):
        self.h.now=NOW+timedelta(days=1);self.new();self.h.now=NOW
        with self.assertRaises(self.h.env['QuotaStateError']):self.new()
        self.assertNotIn(('a','core_daily',rules.windows(NOW)['day']),self.h.rows)
        self.assertEqual(self.new('b')['used'],1)
    def test_duplicate_digest_state_denied(self):
        self.new();row=self.h.rows['a','core_daily',rules.windows(NOW)['day']]
        row.request_hashes*=2;row.used=2
        with self.assertRaises(self.h.env['QuotaStateError']):self.new()
        self.assertEqual(row.used,2)
    def test_legacy_high_water_does_not_reset_on_grant_changes(self):
        self.h.env['_legacy_core_used']=lambda *a:29
        self.assertEqual(self.new()['used'],30)
        with self.assertRaises(self.h.env['CoreQuotaExceeded']):self.new()
        self.h.lifetime.add('a');self.assertEqual(self.new()['used'],31)
    def test_core_owner_lower_ceiling_no_reset(self):
        import sys
        capacity=sys.modules['cwic.capacity_m27b'];capacity.current=lambda:(1,{'core_free':2,'core_plus':150})
        self.new();self.new()
        with self.assertRaises(self.h.env['CoreQuotaExceeded']):self.new()
        capacity.current=lambda:(2,{'core_free':30,'core_plus':150})
        self.assertEqual(self.new()['used'],3)

class LockAndLegacy(TestCase):
    def test_clock_sampled_after_lock(self):
        events=[];key=str(uuid.uuid4());user=object();after=NOW+timedelta(seconds=1)
        def lock(u):events.append('lock');return user
        def clock(n):events.append('clock');return after
        def reserve(u,k,n,p):events.append('reserve');self.assertIs(u,user);self.assertEqual(n,after);return 1
        env=extract({'reserve_core'},dict(require_request_id=rules.require_request_id,transaction=SimpleNamespace(atomic=lambda **k:nullcontext()),_locked_user=lock,_now=clock,reserve_core_locked=reserve))
        self.assertEqual(env['reserve_core'](user,request_id=key),1);self.assertEqual(events,['lock','clock','reserve'])
    def test_combined_inference_locks_before_timestamp(self):
        tree=ast.parse((ROOT/'backend/cwic/inference_budget_r158.py').read_text())
        f=next(n for n in tree.body if getattr(n,'name',None)=='reserve_student_inference')
        block=next(n for n in f.body if isinstance(n,ast.With))
        self.assertEqual([ast.unparse(n.targets[0]) for n in block.body[:2]],['user','now'])
        self.assertEqual([n.value.func.id for n in block.body[2:4]],['reserve_core_locked','reserve_generation_locked'])
    def test_legacy_canonical_and_ambiguous_rows(self):
        day=rules.windows(NOW)['day'];rows=[]
        query=SimpleNamespace(values_list=lambda *k:rows)
        env=extract({'QuotaStateError','_legacy_core_operation','_legacy_core_used'},dict(hashlib=hashlib,CORE_LEGACY_FEATURE='campus_ai_core_r161',CORE_DAILY_PLUS=150,CORE_STORAGE_MAX=rules.CORE_STORAGE_MAX,AcademicUsageM24=SimpleNamespace(objects=SimpleNamespace(filter=lambda **k:query))))
        self.assertEqual(env['_legacy_core_used']('a',day),0)
        rows.append((env['_legacy_core_operation'](day),29));self.assertEqual(env['_legacy_core_used']('a',day),29)
        rows.append(('other',1))
        with self.assertRaises(env['QuotaStateError']):env['_legacy_core_used']('a',day)
        # Storage high-water includes the authorized (separately gated) 500 target.
        rows[:]=[(env['_legacy_core_operation'](day),rules.CORE_STORAGE_MAX)]
        self.assertEqual(env['_legacy_core_used']('a',day),rules.CORE_STORAGE_MAX)
        rows[:]=[(env['_legacy_core_operation'](day),rules.CORE_STORAGE_MAX+1)]
        with self.assertRaises(env['QuotaStateError']):env['_legacy_core_used']('a',day)
    def test_status_uses_locked_current_account_and_preserves_high_water(self):
        import sys
        from types import ModuleType
        access=ModuleType('cwic.access056');access.decisions=lambda u,n:{'paid_access':False}
        cap=ModuleType('cwic.capacity_m27b');cap.current=lambda:(1,{'core_free':30,'core_plus':150})
        events=[];u=object()
        row=SimpleNamespace(used=28,request_hashes=[])
        env=extract({'core_status'},dict(transaction=SimpleNamespace(atomic=lambda:nullcontext()),_locked_user=lambda a:(events.append('lock') or u),_now=lambda n:(events.append('clock') or NOW),windows=rules.windows,_guard_core_window=lambda *a:None,_validate_core_bucket=lambda r:None,_legacy_core_used=lambda *a:31,AIQuotaBucketM25B=SimpleNamespace(objects=SimpleNamespace(filter=lambda **k:SimpleNamespace(first=lambda:row)))))
        with patch.dict(sys.modules,{'cwic.access056':access,'cwic.capacity_m27b':cap}):
            self.assertEqual(env['core_status']('a'),{'used':31,'remaining':0,'limit':30,'reset_date':'2027-01-01'})
        self.assertEqual(events,['lock','clock'])
