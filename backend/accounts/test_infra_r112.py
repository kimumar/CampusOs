"""Native isolated DB evidence and authorization tests; never contact providers."""
from django.test import TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from .models import StudentUser, InfrastructureObservationR96, InfrastructureReservationR97
from .infra_budget_r96 import observe_budget,current_budget,observe_provider
from .infra_reservation_r97 import reserve_obligation,settle_obligation
from .provider_credit_r94 import change_allowance,reserve,CreditDenied

class InfraR112(TransactionTestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='r112-owner@example.test',password='test-only-password')
        self.student=StudentUser.objects.create_user(email='r112-student@example.test',password='test-only-password',email_verified=True)
    def budget(self,actual=0,**kwargs):
        return observe_budget(self.owner,actual=actual,committed=0,reserved=0,projected=actual,evidence='synthetic invoice reference',**kwargs)
    def obligation(self):
        reserve_obligation(self.owner,key='invoice-1',amount=100000,purpose='approved hosting',evidence='synthetic reservation reference')
        settle_obligation(self.owner,key='invoice-1',amount=100000,evidence='synthetic settlement reference')
    def test_exact_matched_settlement(self):
        self.budget();self.obligation();self.budget(100000)
        self.assertEqual(current_budget()['exposure_kobo'],200000)
        self.budget(100000,matched_keys=['invoice-1'])
        self.assertEqual(current_budget()['exposure_kobo'],100000)
    def test_unknown_and_duplicate_matches_rejected(self):
        self.budget();self.obligation()
        for keys in (['missing'],['invoice-1','invoice-1']):
            with self.assertRaises(ValueError):self.budget(100000,matched_keys=keys)
    def test_old_snapshot_blocks(self):
        row=self.budget();InfrastructureObservationR96.objects.filter(pk=row.pk).update(reconciliation_r112=None)
        self.assertFalse(current_budget()['admission_allowed'])
    def test_invalid_overlap(self):
        with self.assertRaises(ValueError):self.budget(100000,ledger_overlap=100000)
    def test_notification_credit_and_revocation(self):
        self.budget();row=change_allowance(self.owner,provider='fcm_wake',action='approve',daily=1,monthly=2,evidence='synthetic provider reference',confirmed=True)
        with self.assertRaises(CreditDenied):reserve('fcm_wake')
        observe_provider(self.owner,provider='fcm_wake',remaining=2,hard_cap=True,evidence='synthetic provider console')
        reserve('fcm_wake')
        with self.assertRaises(CreditDenied):reserve('fcm_wake')
        change_allowance(self.owner,provider='fcm_wake',action='revoke')
        with self.assertRaises(CreditDenied):reserve('fcm_wake')
        row.refresh_from_db();self.assertEqual(row.consumed,1)
    def test_student_cannot_approve(self):
        with self.assertRaises(ValueError):change_allowance(self.student,provider='renewal_mail',action='approve',daily=1,monthly=1,evidence='synthetic provider reference',confirmed=True)
    def test_owner_write_requires_fresh_mfa(self):
        self.client.force_login(self.owner)
        response=self.client.post(reverse('cw_infra_owner_r112'),{'action':'budget','confirm':'yes'})
        self.assertEqual(response.status_code,403)
        self.assertFalse(InfrastructureObservationR96.objects.exists())
