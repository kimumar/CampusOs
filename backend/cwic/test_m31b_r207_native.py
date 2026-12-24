"""Native shared ledger and owner control acceptance; no real inference."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.db import connection,close_old_connections,transaction
from django.test import TransactionTestCase,override_settings
from cwic import capacity_m27b as owner_policy,inference_budget_r158 as budget,career_ai_r139 as career
from cwic.models import ResourceAdmissionR119
from cwic.ai_quota_m25b import free_promo_capacity_ready,core_status

class ResidualNative(TransactionTestCase):
    def setUp(self):
        U=get_user_model();self.owner=U.objects.create_superuser(email='r207-owner@example.test');self.free=U.objects.create_user(email='r207-student@example.test',email_verified=True)
        self.revision=owner_policy.publish(self.owner,0,owner_policy.DEFAULT,'Synthetic residual policy').pk
    def reserve(self,lane,safe=1200):
        with transaction.atomic():budget._reserve_global_locked(safe,lane)
    @override_settings(CW_FREE_PROMO_INFERENCE_ENABLED=True)
    def test_last_slot_readiness_and_paid_borrow(self):
        with patch('cwic.model_policy_r99.configured_policy',return_value={'model':'synthetic'}),patch.object(budget,'capacity',return_value=(1200,('reviewed',self.revision))):
            self.assertFalse(free_promo_capacity_ready());self.assertFalse(free_promo_capacity_ready(require_remaining=False))
        with self.assertRaises(budget.QuotaDenied):self.reserve('free_promo')
        for _ in range(10):self.reserve('paid_academic')
        self.assertEqual(budget.residual_status(1200)['total_reserved_seconds'],1200)
    def test_optional_meter_shares_residual_pool(self):
        auth=(1,1,self.revision,1200);measured=(1200,('reviewed',self.revision));policy={'model':'synthetic'}
        with patch.object(budget,'optional_authority',return_value=auth),patch.object(budget,'capacity',return_value=measured),patch('cwic.inference_gateway_r136._check_model_slot'):
            with self.assertRaises(ValueError):budget.reserve_supervised_optional('owner_optional',str(self.owner.pk),policy,measured,auth,1,check=lambda:None)
            self.assertEqual(budget.residual_status(1200)['residual_remaining_seconds'],0)
            with self.assertRaises(ValueError):budget.reserve_supervised_optional('support_optional',str(self.free.pk),policy,measured,auth,1,check=lambda:None)
            with self.assertRaises(budget.QuotaDenied):self.reserve('free_promo')
        self.assertFalse(ResourceAdmissionR119.objects.filter(pk=budget.OPTIONAL_METERS['owner_optional'],reserved_bytes__gt=0).exists())
    def test_paid_priority_and_denied_write(self):
        career.paid_demand()
        with self.assertRaises(ValueError):budget.reserve_global(1200,lane='career_discovery')
        self.assertFalse(ResourceAdmissionR119.objects.filter(pk=budget.GLOBAL_KEY).exists())
        with transaction.atomic():
            with self.assertRaises(ValueError):career.free_promo_priority_locked()
    def test_owner_revision_and_live_limit_propagation(self):
        with self.assertRaises(PermissionError):owner_policy.publish(self.free,self.revision,owner_policy.DEFAULT,'Not owner')
        with patch('cwic.access056.decisions',return_value={'paid_access':False}):
            self.assertEqual(core_status(self.free)['limit'],30)
            row=owner_policy.publish(self.owner,self.revision,{**owner_policy.DEFAULT,'core_free':8,'shutdown':True},'Reduce and stop')
            self.assertEqual(core_status(self.free)['limit'],8)
            with self.assertRaises(ValueError):owner_policy.permit('free_promo')
            with self.assertRaises(ValueError):owner_policy.publish(self.owner,self.revision,owner_policy.DEFAULT,'Stale revision')
            self.assertEqual(owner_policy.current()[0],row.pk)
    def test_postgres_contended_residual_cap(self):
        if connection.vendor!='postgresql':self.skipTest('PostgreSQL required')
        barrier=Barrier(8)
        def attempt(i):
            close_old_connections()
            try:
                barrier.wait(10)
                try:self.reserve('free_promo' if i<4 else 'paid_academic');return i
                except budget.QuotaDenied:return -1
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=8) as pool:accepted=list(pool.map(attempt,range(8)))
        self.assertEqual(sum(0<=i<4 for i in accepted),0)
        self.assertEqual(sum(i>=4 for i in accepted),4)
        self.assertEqual(budget.residual_status(1200)['total_reserved_seconds'],480)
