"""M45A residual portable checks; Django locks/provider I/O are tested separately."""
import unittest
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
from unittest.mock import patch
from accounts.google_lifecycle_rules_r44 import refresh_witness,assert_refresh_unchanged,assert_latest_order_period
from cwic.academic_actions_m36b import prepare
from cwic.assistant_contract_r136 import ContractDenied

class RefreshWitness(unittest.TestCase):
 def setUp(self):
  self.now=datetime(2026,12,14,tzinfo=timezone.utc)
  self.r=SimpleNamespace(pk=1,user_id=2,provider='google',reference='a'*64,sandbox=False,token_digest='a'*64,state='SUBSCRIPTION_STATE_ACTIVE',expires_at=self.now+timedelta(days=30),checked_at=self.now)
 def test_concurrent_creation_and_deletion(self):
  assert_refresh_unchanged(None,None)
  for a,b in ((None,self.r),(refresh_witness(self.r),None)):
   with self.assertRaises(ValueError):assert_refresh_unchanged(a,b)
 def test_each_witness_change(self):
  before=refresh_witness(self.r);assert_refresh_unchanged(before,self.r)
  for field,value in [('pk',9),('user_id',3),('provider','paystack'),('reference','b'*64),('sandbox',True),('token_digest','b'*64),('state','REFUNDED'),('expires_at',self.now),('checked_at',self.now+timedelta(seconds=1))]:
   with self.subTest(field=field):
    with self.assertRaises(ValueError):assert_refresh_unchanged(before,SimpleNamespace(**(vars(self.r)|{field:value})))
 def test_older_order_cannot_replace_latest(self):
  last=SimpleNamespace(order_id='GPA.latest',service_end=self.now)
  for end in (self.now,self.now-timedelta(days=30)):
   with self.assertRaises(ValueError):assert_latest_order_period(last,{'service_end':end},'GPA.old')
  assert_latest_order_period(last,{'service_end':self.now},'GPA.latest')
  assert_latest_order_period(last,{'service_end':self.now+timedelta(days=30)},'GPA.new')
 def test_missing_receipt_order_is_not_a_new_paid_order(self):
  last=SimpleNamespace(order_id='GPA.latest',service_end=self.now)
  with self.assertRaises(ValueError):assert_latest_order_period(last,None,None)

class StrictAction(unittest.TestCase):
 def test_generated_financial_and_extra_fields_rejected_before_authority(self):
  for bad in (None,[],{}, {'kind':'payout','amount':1},{'kind':'task_complete','title':'task','payment':1},{'kind':'task_reschedule','title':'task'},{'kind':[]},{'kind':'notes_find','query':'x','confirmed':True}):
   with self.subTest(bad=bad),patch('cwic.academic_actions_m36b._ready') as ready:
    with self.assertRaises(ContractDenied):prepare(None,bad,None,None,None)
    ready.assert_not_called()

class HistoricalPaystackWitness(unittest.TestCase):
 def setUp(self):
  self.at=datetime(2026,12,14,tzinfo=timezone.utc)
  self.user=SimpleNamespace(email='test@example.invalid')
  self.payment=SimpleNamespace(pk=1,user_id=2,user=self.user,external_reference='cw_'+'a'*32,plan='monthly',amount_ngn=300,quoted_amount_ngn=300,pricing_basis='intro',verified=True,verified_at=self.at,service_starts_at=self.at,service_ends_at=self.at+timedelta(days=30))
  self.row=SimpleNamespace(pk=3,user_id=2,reference=self.payment.external_reference,amount_kobo=30000,state='verified',checked_at=self.at,provider='paystack',sandbox=False,payment=self.payment)
  self.data={'status':'success','reference':self.row.reference,'amount':30000,'currency':'NGN','domain':'live','id':44,'customer':{'email':self.user.email}}
 def test_identity_independent_of_fee_or_bank(self):
  from accounts.payment_guard034 import historical_paystack_id
  for extra in ({},{'fees':0},{'fees':1200,'channel':'card'}):
   self.assertEqual(historical_paystack_id(self.data|extra,self.row.reference,30000,self.user.email),44)
 def test_no_guess_or_cross_environment(self):
  from accounts.payment_guard034 import historical_paystack_id
  for bad in ({'id':None},{'id':True},{'id':'44'},{'id':0},{'domain':'test'},{'amount':0},{'status':'reversed'},{'customer':{'email':'foreign@example.invalid'}},{'reference':'foreign'}):
   with self.subTest(bad=bad),self.assertRaises(ValueError):historical_paystack_id(self.data|bad,self.row.reference,30000,self.user.email)
 def test_receipt_witness(self):
  from accounts.payment_guard034 import historical_receipt_witness
  baseline=historical_receipt_witness(self.row)
  for bad in ({'sandbox':True},{'state':'refunded'},{'payment':None},{'user_id':5},{'amount_kobo':30001},{'reference':'other'}):
   with self.subTest(bad=bad),self.assertRaises(ValueError):historical_receipt_witness(SimpleNamespace(**(vars(self.row)|bad)))
  self.payment.user.email='changed@example.invalid'
  self.assertNotEqual(historical_receipt_witness(self.row),baseline)
