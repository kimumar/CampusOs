"""Synthetic database settlement identity and capture regression; no provider calls."""
from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone
from .models import (StudentUser, CommerceReceiptM01, GooglePurchaseM01,
    GoogleOrderM01, GoogleSettlementAllocationM01, SettledPaymentEvidenceM13,
    RewardEvidenceCaptureAttemptM13)
from .settled_evidence_m13 import capture, capture_system
from .financial_core_m14 import _verify_evidence
from .business_reconciliation_m17 import inspect_google
from cwic.models import BankStatementLine, BankMovement055m, JournalEntry

@override_settings(DEBUG=False,CW_M14_FINANCIAL_CORE_ENABLED=True)
class GoogleSettlementIdentityR28Tests(TestCase):
    def setUp(self):
        now=timezone.now();start=now-timedelta(days=5);bank=now-timedelta(days=2)
        self.owner=StudentUser.objects.create_superuser('r28-owner@example.test','Synthetic-Only-947!')
        self.user=StudentUser.objects.create_user(email='r28-buyer@example.test',email_verified=True)
        receipt=CommerceReceiptM01.objects.create(user=self.user,provider='google',reference='a'*64,sandbox=False)
        purchase=GooglePurchaseM01.objects.create(receipt=receipt,ciphertext='synthetic')
        self.order=GoogleOrderM01.objects.create(purchase=purchase,order_id='GPA.1234-5678-9012-34567',amount_kobo=100000,developer_net_kobo=85000,state='PROCESSED',service_start=start,service_end=start+timedelta(days=30),event_at=start)
        line=BankStatementLine.objects.create(fingerprint='b'*64,bank_reference='r28-fixture',occurred_at=bank,signed_kobo=85000,imported_by=self.owner)
        journal=JournalEntry.objects.create(reference='r28-fixture',occurred_at=bank,description='Synthetic bank credit')
        self.movement=BankMovement055m.objects.create(statement=line,journal=journal,kind='google_settlement_m01',evidence_sha256='c'*64,reviewed_by=self.owner)
        GoogleSettlementAllocationM01.objects.create(order=self.order,movement=self.movement,gross_kobo=100000,net_kobo=85000)
    def test_internal_primary_key_roundtrip(self):
        self.assertEqual(inspect_google(self.movement.pk)['payments'],[{'id':self.order.pk,'net_kobo':85000}])
        result=capture_system('google',self.movement.pk)
        self.assertEqual(result['state'],'captured')
        self.assertEqual(result['captured'],1)
        row=SettledPaymentEvidenceM13.objects.get(provider='google',source_id=self.order.pk)
        self.assertEqual(_verify_evidence(row).pk,self.order.pk)
        self.assertEqual(capture_system('google',self.movement.pk)['captured'],0)
        self.assertEqual(capture(self.owner,'google',self.movement.pk)['existing'],1)
        self.assertEqual(SettledPaymentEvidenceM13.objects.count(),1)
    def test_capture_unauthorized_has_no_side_effect(self):
        with self.assertRaises(PermissionError):capture(self.user,'google',self.movement.pk)
        self.assertFalse(RewardEvidenceCaptureAttemptM13.objects.exists())
        self.assertFalse(SettledPaymentEvidenceM13.objects.exists())
    def test_changed_net_is_rejected(self):
        capture(self.owner,'google',self.movement.pk)
        row=SettledPaymentEvidenceM13.objects.get(provider='google',source_id=self.order.pk)
        GoogleOrderM01.objects.filter(pk=self.order.pk).update(developer_net_kobo=80000)
        with self.assertRaises(ValueError):_verify_evidence(row)
