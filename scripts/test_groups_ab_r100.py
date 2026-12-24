"""Portable executable rules plus source wiring checks, not native database tests."""
import unittest
from datetime import datetime,timezone
from pathlib import Path
from accounts.championship_prizes_r100 import allocate,configured_cap,final_allocations,position_pools
from accounts.group_d_rules_r70 import ranks
from accounts.academic_sync_rules_r98 import validate_batch,metadata,LEGACY_KINDS,decision,payload_digest
from cwic.resource_limits_r98 import check_capacity,MIN_FREE
ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,10,tzinfo=timezone.utc)
TASK={'id':'t1','title':'Mechanics exam','kind':'exam','due_at':NOW.isoformat(),'created_at':NOW.isoformat(),'updated_at':NOW.isoformat(),'course_id':'c1','course_name':'Mechanics','course_code':'ME101','done':False,'completed_at':'','is_deleted':False}

def task(**kw):return {'kind':'task','id':'t1','expected_revision':0,'expected_digest':None,'deleted':False,'payload':dict(TASK),**kw}

class RankedPrizes(unittest.TestCase):
    def test_individual_top_three(self):
        board=ranks({'a':'a','b':'b','c':'c','d':'d'},{'a':90,'b':80,'c':70,'d':60},1,100)
        self.assertEqual(allocate(board,[2500000,1500000,1000000]),{'a':2500000,'b':1500000,'c':1000000})
    def test_university_pool_conserved(self):
        roster={f'{group}{i}':group for group in 'ABC' for i in range(10)}
        points={uid:90-10*'ABC'.index(group) for uid,group in roster.items()}
        paid=allocate(ranks(roster,points,10,100),[5000000,3000000,2000000]);self.assertEqual(sum(paid.values()),10000000)
        self.assertEqual({paid[f'{g}0'] for g in 'ABC'},{500000,300000,200000})
    def test_ties_pool_and_rounding(self):
        board=ranks({'a':'A','b':'A','c':'B','d':'C'},{'a':10,'b':10,'c':10,'d':5},1,10)
        paid=allocate(board,[11,6,3]);self.assertEqual(paid,{'a':5,'b':4,'c':8,'d':3});self.assertEqual(sum(paid.values()),20)
    def test_zero_score_not_paid(self):
        self.assertEqual(allocate(ranks({'a':'A','b':'B'},{'a':10},1,10),[100,50]),{'a':100})
    def test_invalid_policy_or_conflicting_roster(self):
        for pools in ([],[False],[0,0],[2,3],[10**12,1]):
            with self.assertRaises(ValueError):position_pools(pools)
        with self.assertRaises(ValueError):configured_cap({'cash':1,'limit':10,'position_pools':[100]})
        with self.assertRaises(ValueError):allocate([{'rank':1,'group':'a','positive':['x'],'members':1,'numerator':1},{'rank':2,'group':'b','positive':['x'],'members':1,'numerator':1}],[10,5])
    def test_legacy_and_ranked_final(self):
        self.assertEqual(final_allocations({'cash':15,'winners':['a','b']}),{'a':15,'b':15})
        self.assertEqual(final_allocations({'cash':0,'winners':['a','b'],'cash_allocations':{'a':15}}),{'a':15})
        with self.assertRaises(ValueError):final_allocations({'cash':0,'winners':['a'],'cash_allocations':{'b':15}})
        self.assertEqual(final_allocations({'cancelled':True}),{})
    def test_payment_paths_only_existing_manual_reconciliation(self):
        service=(ROOT/'backend/accounts/group_d_r70.py').read_text()
        self.assertIn('sum(final_allocations(result).values())>funding(c)',service)
        self.assertIn('cash!=final_allocations(final.payload).get(str(winner))',service)
        self.assertIn('cash_winners<=actual',service)
        for path in ('campaign_finance_r65.py','ambassador_prize_r68.py'):
            source=(ROOT/'backend/accounts'/path).read_text();self.assertIn('authorize_award',source);self.assertIn('BankMovement055m.objects.create',source)

class MetadataTask(unittest.TestCase):
    def test_opt_in_task_only_and_v1_isolated(self):
        self.assertEqual(validate_batch([task()],NOW)[0][5],TASK)
        with self.assertRaises(ValueError):validate_batch([task()],NOW,LEGACY_KINDS)
        for payload in ({**TASK,'details':'private'},{**TASK,'done':True},{**TASK,'kind':'other'},{**TASK,'completed_at':NOW.isoformat()}):
            with self.assertRaises(ValueError):validate_batch([task(payload=payload)],NOW)
    def test_tombstone_and_conflict(self):
        with self.assertRaises(ValueError):validate_batch([task(deleted=True)],NOW)
        tomb=validate_batch([task(deleted=True,payload={**TASK,'is_deleted':True})],NOW)[0][5]
        self.assertEqual(set(tomb),{'id','updated_at','is_deleted'})
        self.assertEqual(decision(3,True,tomb,3,payload_digest(tomb),False,TASK),'conflict')
        self.assertEqual(decision(3,False,TASK,2,payload_digest(TASK),False,{**TASK,'title':'New'}),'conflict')
    def test_private_detail_stays_device_only(self):
        storage=(ROOT/'mobile/lib/services/academic_task_storage.dart').read_text()
        projection=storage.split('static Map<String,dynamic> _metadata')[1].split('static Map<String,dynamic>? metadataForSync')[0]
        self.assertNotIn("'details'",projection);self.assertIn("next['details']=old is Map",storage)

class Limits(unittest.TestCase):
    def test_process_pressure(self):
        check_capacity(MIN_FREE,0,94.9,94,100)
        for current,limit in [(95,100),(100,100),(1,0),(-1,100)]:
            with self.assertRaises(ValueError):check_capacity(MIN_FREE,0,94,current,limit)
    def test_bad_memory_measurements(self):
        for value in (float('nan'),float('inf'),-1,'90',True):
            with self.assertRaises(ValueError):check_capacity(MIN_FREE,0,value)
