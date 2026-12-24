"""Native acceptance fixtures: no real model, network, or policy activation."""
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase
from cwic import capacity_m27b as c
from cwic.capacity_rules_m27b import TARGET_DEFAULT
from cwic.models import ResourceAdmissionR119


class M35CNative(TransactionTestCase):
    def setUp(self):
        U=get_user_model()
        self.owner=U.objects.create_superuser(email='m35c-owner@example.test')
        self.student=U.objects.create_user(email='m35c-student@example.test',email_verified=True)

    def test_proposals_never_activate_and_share_revision(self):
        initial=c.configuration()
        self.assertEqual(initial,(0,c.DEFAULT,TARGET_DEFAULT))
        with self.assertRaises(PermissionError):c.publish(self.student,0,None,'not owner',targets=TARGET_DEFAULT)
        targets={**TARGET_DEFAULT,'core_plus':280,'profile_seconds':{'simple':15,'standard':30,'advanced':60,'complex':120}}
        row=c.publish(self.owner,0,None,'Proposed targets',targets=targets)
        self.assertEqual(c.configuration(),(row.pk,c.DEFAULT,targets))
        self.assertEqual(c.profile_seconds('simple',10),15)
        self.assertEqual(c.profile_seconds('simple',None),120)
        with self.assertRaises(ValueError):c.publish(self.owner,0,c.DEFAULT,'stale')
        with self.assertRaises(ValueError):c.publish(self.owner,row.pk,{**c.DEFAULT,'core_plus':300},'premature activation')
        with patch('cwic.access056.decisions',return_value={'paid_access':True}):
            from cwic.ai_quota_m25b import core_status
            self.assertEqual(core_status(self.student)['limit'],150)
        row2=c.publish(self.owner,row.pk,{**c.DEFAULT,'daily_seconds':3600},'Conserve')
        self.assertEqual(c.configuration()[0],row2.pk)
        self.assertEqual(c.configuration()[2],targets)
        self.assertEqual(c.current()[1]['plus_daily'],10)
        self.assertEqual(c.current()[1]['plus_monthly'],200)

    def test_optional_pressure_does_not_open_paid_breaker_and_recovers(self):
        def pressure(*,lane):
            if lane!='paid_academic':raise ValueError('synthetic moderate pressure')
        with patch('accounts.optional_cost_r98.require_optional_budget'),patch('cwic.resource_limits_r98.optional_resource_check',side_effect=pressure):
            with self.assertRaises(ValueError):c.health_check('career_discovery')
            self.assertTrue(ResourceAdmissionR119.objects.filter(pk=c.OPTIONAL_COOLDOWN).exists())
            self.assertFalse(ResourceAdmissionR119.objects.filter(pk=c.COOLDOWN).exists())
            c.health_check('paid_academic')
            with self.assertRaisesRegex(ValueError,'cooldown'):c.health_check('career_discovery')
        ResourceAdmissionR119.objects.filter(pk=c.OPTIONAL_COOLDOWN).update(window=0)
        with patch('accounts.optional_cost_r98.require_optional_budget'),patch('cwic.resource_limits_r98.optional_resource_check'):
            c.health_check('career_discovery');c.health_check('paid_academic')
        with patch('accounts.optional_cost_r98.require_optional_budget',side_effect=ValueError('Budget unavailable')):
            with self.assertRaisesRegex(ValueError,'Budget unavailable'):c.health_check('paid_academic')
