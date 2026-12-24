"""R286 OWNER1 current policy, executed without a model, database or provider."""
import unittest,sys,uuid
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace,ModuleType
from unittest.mock import Mock,patch
from cwic import ai_quota_rules_m25b as quotas,capacity_rules_m27b as capacity,chat_service_r161 as chat
from cwic.generation_entitlement_r99 import eligible
from accounts.financial_core_rules_m14 import legacy_pool_period,university_monthly_profit_preview
from scripts.test_m30c_r205 import extract
NOW=datetime(2026,12,15,tzinfo=timezone.utc)
class OwnerPolicy(unittest.TestCase):
 def test_current_limits(self):
  self.assertEqual(quotas.quota_limits('free'),dict(core_daily=30,generation_daily=0,generation_monthly=0))
  self.assertEqual(quotas.quota_limits('plus'),dict(core_daily=150,generation_daily=10,generation_monthly=200))
  self.assertEqual(quotas.lane_allocation(7200,'free_promo'),0)
 def test_old_owner_policy_read_not_republished(self):
  old={**capacity.DEFAULT,'free_promo':True,'promo_daily':1,'promo_monthly':3}
  self.assertEqual(capacity.validated(old),capacity.DEFAULT)
  self.assertTrue(old['free_promo']);self.assertFalse(capacity.lane_allowed(old,'free_promo'))
  for raw in (old,{**capacity.DEFAULT,'free_promo':True},{**capacity.DEFAULT,'promo_monthly':1}):
   with self.assertRaises(ValueError):capacity.require_publishable(raw)
  self.assertEqual(capacity.require_publishable(capacity.DEFAULT),capacity.DEFAULT)
 def test_historical_lane_usage_preserved(self):
  used={'paid_academic':240,'free_promo':120,'career_discovery':120}
  self.assertIsNone(capacity.reserve_lanes(1200,used,480,'free_promo',1))
  self.assertEqual(capacity.reserve_lanes(1200,used,480,'paid_academic',720),(960,1200,960))
  self.assertEqual(used['free_promo'],120)
 def test_free_admission_denied_before_quota(self):
  a=ModuleType('cwic.access056');a.decisions=lambda u,n:{'paid_access':False}
  env=extract({'free_promo_runtime_enabled','_generation_tier','free_promo_capacity_ready'}, {})
  with patch.dict(sys.modules,{'cwic.access056':a}):
   self.assertFalse(env['free_promo_runtime_enabled']());self.assertFalse(env['free_promo_capacity_ready']());self.assertFalse(env['free_promo_capacity_ready'](require_remaining=False))
   with self.assertRaises(PermissionError):env['_generation_tier'](object(),'free_promo',NOW)
   with self.assertRaises(PermissionError):env['_generation_tier'](object(),'paid_academic',NOW)
 def test_generated_and_reuse_delivery_require_current_plus(self):
  for key in ('generated','reuse_approved'):
   check=Mock(return_value=True)
   for tier in ('free',None,'trial'):
    self.assertFalse(chat.result_delivery_authorized({key:True,'generation_tier':tier},lambda:True,check))
   check.assert_not_called()
   self.assertTrue(chat.result_delivery_authorized({key:True,'generation_tier':'plus'},lambda:True,check))
   check.assert_called_once_with('chat')
   self.assertFalse(chat.result_delivery_authorized({key:True,'generation_tier':'plus'},lambda:True,lambda _:False))
  self.assertTrue(chat.result_delivery_authorized({'generated':False},lambda:True,lambda _:False))
 def test_direct_free_generation_no_model_or_policy_read(self):
  auth=Mock(return_value=True);policy=Mock();f=extract({'run_paid'},dict(generation_features=lambda _:None,PermissionDenied=PermissionError,configured_policy=policy),path='backend/cwic/academic_assistant_views_r90.py')['run_paid']
  with self.assertRaises(PermissionError):f('a',auth,{},origin='free_promo',reuse_receipt='old')
  auth.assert_not_called();policy.assert_not_called()
class PaidReceipt(unittest.TestCase):
 def test_payment_proof_ownership_and_revocation(self):
  # ORM chain is mocked; the production predicate and independent proof call execute.
  u=SimpleNamespace(is_authenticated=True,is_active=True,email_verified=True,complimentary_lifetime=False,paid_until=NOW+timedelta(days=2),google_paid_until=None)
  pay=object();row=SimpleNamespace(pk=8,payment=pay,state='verified');opay=Mock();opay.select_related.return_value.order_by.return_value=[row];stack=Mock();stack.return_value.exclude.return_value.filter.side_effect=lambda **k:opay if k['provider']=='opay' else SimpleNamespace(exists=lambda:False)
  modules={n:ModuleType(n) for n in ['django.db.models','django.utils','accounts.models','accounts.sponsored_access_r100','accounts.opay_live_m51a']}
  modules['django.db.models'].F=lambda k:Mock();modules['django.utils'].timezone=SimpleNamespace(now=lambda:NOW);modules['accounts.models'].CommerceReceiptM01=SimpleNamespace(objects=SimpleNamespace(filter=stack));modules['accounts.models'].GoogleOrderM01=Mock();modules['accounts.sponsored_access_r100'].current_end=lambda *a:None
  proof=Mock(return_value=row);modules['accounts.opay_live_m51a'].require_live_evidence=proof
  # F expression multiplication uses a mock that supports operators.
  from unittest.mock import MagicMock
  modules['django.db.models'].F=lambda k:MagicMock()
  with patch.dict(sys.modules,modules):
   self.assertTrue(eligible(u,NOW));proof.assert_called_once_with(pay)
   args=stack.call_args.kwargs;self.assertIs(args['payment__user'],u);self.assertFalse(args['sandbox']);self.assertTrue(args['payment__verified']);self.assertEqual(args['state'],'verified');stack.return_value.exclude.assert_called_with(payment__reversals055k__isnull=False)
   proof.return_value=SimpleNamespace(pk=9,state='verified');self.assertFalse(eligible(u,NOW))
   proof.return_value=SimpleNamespace(pk=8,state='pending');self.assertFalse(eligible(u,NOW))
   proof.side_effect=ValueError('contract disabled');self.assertFalse(eligible(u,NOW))
   proof.reset_mock();opay.select_related.return_value.order_by.return_value=[row,row];self.assertFalse(eligible(u,NOW));proof.assert_not_called()
   u.paid_until=NOW;self.assertFalse(eligible(u,NOW))
class FinancialPolicy(unittest.TestCase):
 def test_local_calendar_cutover(self):
  b=datetime(2026,12,13,23,tzinfo=timezone.utc)
  self.assertTrue(legacy_pool_period(b-timedelta(seconds=1)));self.assertFalse(legacy_pool_period(b));self.assertTrue(legacy_pool_period(b,end=True));self.assertFalse(legacy_pool_period(b+timedelta(seconds=1),end=True))
  with self.assertRaises(ValueError):legacy_pool_period(datetime(2026,12,14))
 def test_exact_positive_net_not_gross(self):
  d=dict(settled_revenue_kobo=100000,refunds_kobo=10000,commissions_kobo=10000,attributable_cost_kobo=15000,allocated_shared_cost_kobo=10000,taxes_kobo=5000,approved_reserve_kobo=10000)
  r=university_monthly_profit_preview(**d);self.assertEqual(r['eligible_net_profit_kobo'],50000);self.assertEqual(r['pool_kobo'],10000)
  self.assertEqual(university_monthly_profit_preview(**{**d,'refunds_kobo':200000})['pool_kobo'],0)
  for v in (True,-1,1.5):
   with self.assertRaises(ValueError):university_monthly_profit_preview(**{**d,'commissions_kobo':v})
 def test_no_new_legacy_activation(self):
  audit=Mock();create=Mock();env=dict(transaction=SimpleNamespace(atomic=lambda fn:fn),owner=Mock(),_gate=Mock(),_lock_business=Mock(),PROGRAMMES={'campus','profit','achievement'},legacy_pool_period=legacy_pool_period,timezone=SimpleNamespace(now=lambda:NOW,is_naive=lambda d:d.utcoffset() is None),BusinessPolicyM09=SimpleNamespace(objects=SimpleNamespace(select_for_update=lambda:SimpleNamespace(get=lambda **kw:SimpleNamespace(pk=1,effective_at=NOW,configuration={})))),RewardProgrammeActivationM14=SimpleNamespace(objects=SimpleNamespace(filter=lambda **kw:SimpleNamespace(order_by=lambda *a:SimpleNamespace(first=lambda:None)),create=create)),validate=lambda x:x,audit=audit)
  m=ModuleType('accounts.business_m09');m.current=lambda _: (SimpleNamespace(pk=1),None)
  env.update(__name__='accounts.financial_core_m14',__package__='accounts')
  fn=extract({'activate_programme'},env,path='backend/accounts/financial_core_m14.py')['activate_programme']
  with patch.dict(sys.modules,{'accounts.business_m09':m}):
   for programme in ('campus','profit'):
    with self.assertRaises(ValueError):fn(SimpleNamespace(pk='owner'),programme,1,0,True,'review')
   create.assert_not_called();audit.assert_not_called()
   fn(SimpleNamespace(pk='owner'),'achievement',1,0,True,'review');create.assert_called_once()
 def test_new_campus_evidence_held_without_creating_legacy_batch(self):
  activation=Mock();row=SimpleNamespace(campus_attribution_verified=True,university_id=1,membership_verified_at=NOW,bank_at=NOW)
  env=dict(transaction=SimpleNamespace(atomic=lambda fn:fn),_lock_business=Mock(),SettledPaymentEvidenceM13=SimpleNamespace(objects=SimpleNamespace(select_for_update=lambda:SimpleNamespace(get=lambda **kw:row))),legacy_pool_period=legacy_pool_period,activation_for=activation)
  fn=extract({'accrue_campus_evidence'},env,path='backend/accounts/financial_core_m14.py')['accrue_campus_evidence']
  self.assertEqual(fn(1)['status'],'owner1_monthly_pool_pending');activation.assert_not_called()
