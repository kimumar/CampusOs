"""Native owner/admission/cooldown and database concurrency fixtures."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier,Event
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.db import connection,close_old_connections,transaction
from django.test import TransactionTestCase
from . import capacity_m27b as c
from .inference_budget_r158 import _reserve_global_locked,QuotaDenied,GLOBAL_KEY,RESERVE_SECONDS
from .models import ResourceAdmissionR119

class CapacityNative(TransactionTestCase):
    def setUp(self):
        U=get_user_model();self.owner=U.objects.create_superuser(email='r172-cap-owner@example.test');self.student=U.objects.create_user(email='r172-cap-student@example.test')
    def test_owner_revision_shutdown_and_recovery(self):
        with self.assertRaises(PermissionError):c.publish(self.student,0,c.DEFAULT,'not owner')
        row=c.publish(self.owner,0,{**c.DEFAULT,'shutdown':True},'Emergency review')
        with self.assertRaises(ValueError):c.publish(self.owner,0,c.DEFAULT,'stale revision')
        for lane in (*c.LANES,'staging_benchmark'):
            with self.assertRaises(ValueError):c.permit(lane)
        c.publish(self.owner,row.pk,{**c.DEFAULT,'daily_seconds':1200},'Controlled recovery')
        self.assertEqual(c.checked_capacity(7200)[0],1200)
        self.assertEqual(c.permit('paid_academic'),c.current()[0])
    def test_chat04_quota_revision_and_storage_metadata(self):
        from .ai_quota_m25b import core_status
        self.student.email_verified=True;self.student.save(update_fields=['email_verified'])
        with patch('cwic.access056.decisions',return_value={'paid_access':False}):
            self.assertEqual(core_status(self.student)['limit'],30)
            c.publish(self.owner,0,{**c.DEFAULT,'core_free':9,'archive_days':60,'context_plus':2},'Reduce quotas within approved limits')
            self.assertEqual(core_status(self.student)['limit'],9)
        from .capacity_rules_m27b import chat_limits
        self.assertEqual(chat_limits(c.current()[1])['archive_days'],60)
    def test_pressure_cooldown_and_cost_failure(self):
        with patch('accounts.optional_cost_r98.require_optional_budget',return_value=None),patch('cwic.resource_limits_r98.optional_resource_check',side_effect=ValueError('pressure')):
            with self.assertRaises(ValueError):c.health_check('paid_academic')
        self.assertTrue(ResourceAdmissionR119.objects.filter(pk=c.COOLDOWN).exists())
        with patch('accounts.optional_cost_r98.require_optional_budget',return_value=None),patch('cwic.resource_limits_r98.optional_resource_check',return_value=None):
            with self.assertRaisesRegex(ValueError,'cooldown'):c.health_check('paid_academic')
            ResourceAdmissionR119.objects.filter(pk=c.COOLDOWN).update(window=0);c.health_check('paid_academic')
        with patch('accounts.optional_cost_r98.require_optional_budget',side_effect=ValueError('stale cost')):
            with self.assertRaisesRegex(ValueError,'stale cost'):c.health_check('paid_academic')
    def test_bounded_queue(self):
        c.publish(self.owner,0,{**c.DEFAULT,'queue_limit':1},'Test bounded waiting')
        with patch('cwic.career_ai_r139.paid_demand'):
            with c.ticket('paid_academic') as wait:
                self.assertEqual(wait,2)
                with self.assertRaisesRegex(ValueError,'full'):
                    with c.ticket('paid_academic'):pass
            with c.ticket('paid_academic') as wait:self.assertEqual(wait,2)
        c.telemetry('paid_academic','completed');self.assertTrue(ResourceAdmissionR119.objects.filter(pk='m27b-metric:paid_academic:completed',reserved_bytes=1).exists())
    def test_postgres_shared_global_budget(self):
        if connection.vendor!='postgresql':self.skipTest('PostgreSQL row locks required')
        barrier=Barrier(10)
        def call(i):
            close_old_connections()
            try:
                barrier.wait(10)
                with transaction.atomic():_reserve_global_locked(RESERVE_SECONDS*3,'paid_academic')
                return True
            except QuotaDenied:return False
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=10) as ex:r=list(ex.map(call,range(10)))
        self.assertEqual(sum(r),3);self.assertEqual(ResourceAdmissionR119.objects.get(pk=GLOBAL_KEY).reserved_bytes,RESERVE_SECONDS*3)
