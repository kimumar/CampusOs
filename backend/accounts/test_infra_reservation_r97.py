"""Native database acceptance fixtures, no external payment or network calls."""
from django.test import TransactionTestCase
from django.utils import timezone
from datetime import timedelta
from .models import StudentUser,InfrastructureReservationR97
from .infra_budget_r96 import observe_budget,current_budget
from .infra_reservation_r97 import reserve_obligation,settle_obligation

class InfraReservationR97(TransactionTestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='r97-budget@example.test',password='test-only-password',email_verified=True)
        self.other=StudentUser.objects.create_user(email='r97-student@example.test',password=None,email_verified=True)
    def observe(self,projected=0):
        return observe_budget(self.owner,actual=0,committed=0,reserved=0,projected=projected,evidence='isolated test invoice')
    def reserve(self,key='a',amount=100000,owner=None):
        return reserve_obligation(owner or self.owner,key=key,amount=amount,purpose='test existing hosting',evidence='isolated test obligation')
    def test_missing_budget_and_nonowner(self):
        with self.assertRaises(ValueError):self.reserve()
        self.observe()
        with self.assertRaises(ValueError):self.reserve(owner=self.other)
    def test_idempotence_and_projected_cap(self):
        self.observe(projected=300000)
        self.assertEqual(self.reserve().pk,self.reserve().pk)
        with self.assertRaises(ValueError):self.reserve(amount=100001)
        self.reserve('b')
        with self.assertRaises(ValueError):self.reserve('c',1)
        self.assertEqual(current_budget()['tracked_pending_kobo'],200000)
    def test_overage_and_settlement_replay(self):
        self.observe();self.reserve()
        def settle(amount):return settle_obligation(self.owner,key='a',amount=amount,evidence='isolated test settlement')
        settle(500001);settle(500001)
        with self.assertRaises(ValueError):settle(0)
        self.assertFalse(current_budget()['admission_allowed'])
        self.assertEqual(current_budget()['tracked_settled_kobo'],500001)
    def test_prior_month_pending_never_disappears(self):
        self.observe();self.reserve()
        InfrastructureReservationR97.objects.filter(pk='a').update(month=timezone.now().date()-timedelta(days=40))
        self.assertEqual(current_budget()['tracked_pending_kobo'],100000)
