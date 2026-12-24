"""Portable policy and source wiring tests. Native DB locking and Dart runtime are separate."""
import unittest, uuid
from datetime import datetime,timedelta,timezone
from pathlib import Path
from cwic.subscription_rules055i import snapshot, offline_hours
from cwic.ai_quota_rules_m25b import request_hash,quota_limits,reserve_decision,windows,lane_allocation
from cwic.test_entitlement_consumer_inventory_r193 import user
ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,13,tzinfo=timezone.utc)
KEY='synthetic-secret-for-portable-test'
def read(p):return (ROOT/p).read_text()
class AccountPolicy(unittest.TestCase):
 def test_independent_paid_overlap(self):
  u=user(paid_until=NOW+timedelta(hours=1),sponsored_until=NOW+timedelta(days=3))
  self.assertEqual(snapshot(u,NOW)['paid_expires_at'],u.sponsored_until)
  self.assertTrue(snapshot(u,u.paid_until)['paid_access'])
  self.assertFalse(snapshot(u,u.sponsored_until)['paid_access'])
 def test_paid_end_not_extended_by_trial(self):
  u=user(paid_until=NOW+timedelta(minutes=1),trial_expires_at=NOW+timedelta(days=3))
  self.assertEqual(snapshot(u,NOW)['paid_expires_at'],u.paid_until)
  self.assertFalse(snapshot(u,u.paid_until)['paid_access'])
 def test_lifetime_still_requires_verified_identity(self):
  self.assertTrue(snapshot(user(complimentary_lifetime=True),NOW)['paid_access'])
  self.assertFalse(snapshot(user(complimentary_lifetime=True,email_verified=False),NOW)['paid_access'])
 def test_premium_cap_preserved(self):
  self.assertEqual(offline_hours(100,signed=True),48)
 def test_cross_device_and_tier_key_is_one_account_key(self):
  r=str(uuid.uuid4()); a=request_hash(KEY,'a','generation',r,{'device':'1','tier':'plus'})
  b=request_hash(KEY,'a','generation',r,{'device':'2','tier':'free'})
  self.assertEqual(a,b);self.assertEqual(reserve_decision(1,1,b,[a],'generation_daily'),'replay')
  self.assertNotEqual(a,request_hash(KEY,'b','generation',r))
  self.assertNotEqual(a,request_hash(KEY,'a','core',r))
 def test_grant_changes_do_not_reset_bucket(self):
  r=str(uuid.uuid4());a=request_hash(KEY,'a','core',r)
  self.assertEqual(reserve_decision(31,quota_limits('free')['core_daily'],a,[]),'exhausted')
  self.assertEqual(reserve_decision(31,quota_limits('plus')['core_daily'],a,[]),'reserve')
  self.assertEqual(reserve_decision(31,quota_limits('plus')['core_daily'],a,[a]),'replay')
 def test_unchanged_limits_and_lagos_window(self):
  self.assertEqual(quota_limits('free'),dict(core_daily=30,generation_daily=0,generation_monthly=0))
  self.assertEqual(quota_limits('plus'),dict(core_daily=150,generation_daily=10,generation_monthly=200))
  self.assertEqual(lane_allocation(10000,'free_promo'),0)
  before=datetime(2026,12,31,22,59,tzinfo=timezone.utc);after=before+timedelta(minutes=1)
  self.assertNotEqual(windows(before)['month'],windows(after)['month'])
class Wiring(unittest.TestCase):
 def test_free_identity_not_cutoff(self):
  a=read('mobile/lib/services/auth_api.dart');s=read('mobile/lib/services/subscription055i.dart')
  self.assertIn('=> verified!=null;',s);self.assertNotIn('freeOfflineUntil',a)
  self.assertIn('!legalReviewRequired',a);self.assertIn("cached['refresh_digest']!=await CampusTrust.digest",a)
 def test_premium_separate_from_identity(self):
  a=read('mobile/lib/services/auth_api.dart');self.assertIn("if(versionCurrent && clockSafe && cached['certificate_digest']==digest)",a)
  self.assertIn("_signedPremiumExpiry?.isAfter(_trustedNow())==true",a);self.assertIn('Subscription055i.currentPremium(account,_trustedNow())',a)
 def test_recoverable_failure_keeps_session(self):
  a=read('mobile/lib/services/auth_api.dart');s=read('mobile/lib/services/subscription055i.dart')
  self.assertIn('status==408 || status==409 || status==429 || status>=500',s)
  self.assertIn('_confirmedRefreshRejection(error)',a);self.assertIn('_pauseOnlinePublication(error.status)',a)
  self.assertIn('writeVerifiedAccount(cached,refresh:nextRefresh,certificate:null',a)
  self.assertEqual(a.count('Session awaiting verification. Please retry online.'),2)
  self.assertIn('Online access awaiting verification',s)
 def test_explicit_replay_still_revokes(self):
  t=read('backend/cwic/trust052.py');self.assertIn("'code':'refresh_proof_rejected'},status=409",t)
  self.assertIn("'code':'refresh_session_rejected'},status=401",t)
  self.assertIn('if not hmac.compare_digest(s.refresh_digest,digest):',t);self.assertIn('bump_entitlement(u)',t)
 def test_quota_lock_and_domain_scope_unchanged(self):
  t=read('backend/cwic/ai_quota_m25b.py');self.assertIn('select_for_update().get(pk=user_id',t)
  self.assertIn("str(locked.pk), 'core', request_id",t);self.assertIn("str(user.pk), 'generation', request_id",t)
  self.assertIn('for row in (monthly, previous_month)',t);self.assertIn('if digest in prior.request_hashes:',t)
 def test_no_fake_offline_warning(self):
  h=read('mobile/lib/screens/home_screen.dart');self.assertIn('AuthApi.onlineAvailabilityMessage',h);self.assertNotIn('You’re using offline tools',h)
 def test_recovery_still_requires_secure_identity(self):
  a=read('mobile/lib/services/auth_api.dart');self.assertIn('CampusTrust.verifyFreeLocalIdentity',a)
  self.assertIn('recordEntitlementVersion(id,version,rejectOlder:true)',a);self.assertIn('authority!=_offlineAuthorityGeneration',a)

class SharedQuotaSourceExecution(unittest.TestCase):
 """Execute existing reservation bodies with a synthetic serialized row store.
 This is not ORM or PostgreSQL transaction evidence; real locks are staged.
 """
 def setUp(self):
  import ast,sys,types
  from threading import RLock
  from types import SimpleNamespace
  from unittest.mock import patch
  from cwic import ai_quota_rules_m25b as rules
  self.rows={};self.locks={};self.lifetime=set();self.now=NOW
  class Row:
   def __init__(self,day):self.used=0;self.request_hashes=[];self.window_start=day
   def save(self,**kwargs):pass
  def bucket(u,kind,day,**kwargs):return self.rows.setdefault((u.pk,kind,day),Row(day))
  class Rows(list):
   def filter(self,**kw):
    return Rows(r for r in self if ('window_start__gt' not in kw or r.window_start>kw['window_start__gt']) and ('window_start__gte' not in kw or r.window_start>=kw['window_start__gte']))
   def exists(self):return bool(self)
   def only(self,*args):return self
   def first(self):return self[0] if self else None
  def filter_rows(user,kind,**kw):
   result=Rows()
   for (account,k,d),r in self.rows.items():
    if account!=user.pk or k!=kind:continue
    if 'window_start' in kw and d!=kw['window_start']:continue
    if 'window_start__gt' in kw and d<=kw['window_start__gt']:continue
    if 'window_start__gte' in kw and d<kw['window_start__gte']:continue
    if 'window_start__lt' in kw and d>=kw['window_start__lt']:continue
    result.append(r)
   return result
  fake_access=types.ModuleType('cwic.access056');fake_access.decisions=lambda u,now:{'paid_access':u.pk in self.lifetime}
  fake_capacity=types.ModuleType('cwic.capacity_m27b');fake_capacity.current=lambda:(1,dict(core_free=30,core_plus=150,plus_daily=10,plus_monthly=200,promo_daily=0,promo_monthly=0))
  self.patch=patch.dict(sys.modules,{'cwic.access056':fake_access,'cwic.capacity_m27b':fake_capacity});self.patch.start();self.addCleanup(self.patch.stop)
  env={k:getattr(rules,k) for k in dir(rules) if not k.startswith('_')}
  env.update(__name__='cwic.ai_quota_m25b',__package__='cwic',settings=SimpleNamespace(SECRET_KEY=KEY),_bucket=bucket,_prune_user_buckets=lambda *a:None,_legacy_core_used=lambda *a:0,_mirror_legacy_core=lambda *a:None,_now=lambda now:now,_generation_tier=lambda u,l,n:'plus' if u.pk in self.lifetime and l=='paid_academic' else (_ for _ in ()).throw(PermissionError('Free Logical-only')),AIQuotaBucketM25B=SimpleNamespace(objects=SimpleNamespace(filter=filter_rows)),AcademicUsageM24=SimpleNamespace(objects=SimpleNamespace(filter=lambda **kwargs:Rows())),CORE_LEGACY_FEATURE='campus_ai_core_r161')
  tree=ast.parse(read('backend/cwic/ai_quota_m25b.py'))
  names={'CoreQuotaExceeded','GenerationQuotaExceeded','QuotaReplay','QuotaStateError','_validate_bucket','_validate_core_bucket','_guard_core_window','reserve_core_locked','_generation_receipts','reserve_generation_locked'}
  selected=ast.Module(body=[n for n in tree.body if getattr(n,'name',None) in names],type_ignores=[])
  exec(compile(selected,'existing_quota_source','exec'),env);self.env=env
  self.accounts={k:SimpleNamespace(pk=k) for k in ('a','b')};self.locks={k:RLock() for k in self.accounts}
 def reserve(self,account,key,domain='core',payload=None):
  u=self.accounts[account]
  with self.locks[account]:
   if domain=='core':return self.env['reserve_core_locked'](u,key,self.now,payload)
   return self.env['reserve_generation_locked'](u,'paid_academic' if account in self.lifetime else 'free_promo',key,self.now,payload)
 def test_existing_core_two_threads_serialized_replay(self):
  from concurrent.futures import ThreadPoolExecutor
  from threading import Barrier
  key=str(uuid.uuid4());barrier=Barrier(2)
  def attempt(device):
   barrier.wait(timeout=5)
   try:self.reserve('a',key,payload={'device':device});return 'accepted'
   except self.env['QuotaReplay']:return 'replay'
  with ThreadPoolExecutor(max_workers=2) as pool: outcomes=list(pool.map(attempt,[1,2]))
  self.assertEqual(sorted(outcomes),['accepted','replay']);self.assertEqual(self.rows['a','core_daily',windows(NOW)['day']].used,1)
  self.assertEqual(self.reserve('b',key)['used'],1)
 def test_existing_generation_transition_shares_receipts(self):
  key=str(uuid.uuid4());self.lifetime.add('a');self.reserve('a',key,'generation')
  with self.assertRaises(self.env['QuotaReplay']):self.reserve('a',key,'generation',{'changed':True})
  self.assertEqual(self.reserve('a',str(uuid.uuid4()),'generation')['daily_remaining'],8)
  self.lifetime.remove('a')
  with self.assertRaises(PermissionError):self.reserve('a',str(uuid.uuid4()),'generation')
  with self.assertRaises(PermissionError):self.reserve('b',key,'generation')
  self.lifetime.add('b');self.assertEqual(self.reserve('b',key,'generation')['daily_remaining'],9)

if __name__=='__main__':unittest.main()
