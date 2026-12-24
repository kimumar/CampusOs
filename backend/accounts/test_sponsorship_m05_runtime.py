"""Django acceptance tests for isolated database; not live bank or provider calls."""
import hashlib
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone
from cwic.models import University, Department, AcademicUnit, AcademicMembership, FinanceAttachment, BankStatementLine, JournalLine
from cwic.subscription_rules055i import snapshot
from .models import StudentUser, SubscriptionPayment, StudentCommissionM01
from .sponsorship_m05 import register, create_agreement, fund, allocate, revoke_agreement, revoke_seat

@override_settings(CW_TRUST_ENABLED=False)
class SponsorshipRuntimeM05(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser('owner@example.test','SyntheticOnlyM05!')
        self.student=StudentUser.objects.create_user('student@example.test','SyntheticOnlyM05!',email_verified=True)
        self.other=StudentUser.objects.create_user('other@example.test','SyntheticOnlyM05!',email_verified=True)
        self.uni=University.objects.create(code='m05-u',name='Test University')
        dep=Department.objects.create(code='m05-d',name='Test Department')
        unit=AcademicUnit.objects.create(university=self.uni,department=dep,faculty='Science')
        for u in (self.student,self.other):AcademicMembership.objects.create(user=u,unit=unit,verified=True,level='100')
        self.sponsor=register(self.owner,'Synthetic sponsor','SP-M05')
        self.contract=self.evidence(b'synthetic contract')
        self.bank=self.evidence(b'synthetic bank credit')
        self.agreement=create_agreement(self.owner,self.sponsor.pk,self.uni.pk,'A-M05',1,75000,self.contract)
        self.line=BankStatementLine.objects.create(fingerprint='a'*64,bank_reference='M05-TEST-CREDIT',occurred_at=timezone.now(),signed_kobo=75000,imported_by=self.owner)
    def evidence(self,content):
        digest=hashlib.sha256(content).hexdigest()
        FinanceAttachment.objects.create(sha256=digest,content=content,content_type='text/plain',size=len(content),uploaded_by=self.owner)
        return digest
    def test_default_disabled(self):
        with patch('accounts.sponsorship_m05.enabled',return_value=False):
            with self.assertRaises(ValueError):fund(self.owner,self.agreement.pk,self.line.pk,self.bank)
    @patch('accounts.sponsorship_m05.enabled',return_value=True)
    def test_funding_allocation_expiry_and_revoke(self,_):
        a=fund(self.owner,self.agreement.pk,self.line.pk,self.bank)
        self.assertEqual(a.state,'active')
        self.assertEqual(JournalLine.objects.filter(entry__reference=f'sponsorship-funding:{a.pk}',account='bank').get().debit_kobo,75000)
        seat=allocate(self.owner,a.pk,self.student.pk)
        self.student.refresh_from_db();self.assertEqual(snapshot(self.student,timezone.now())['state'],'sponsored')
        with self.assertRaises(ValueError):allocate(self.owner,a.pk,self.other.pk)
        self.assertFalse(SubscriptionPayment.objects.exists());self.assertFalse(StudentCommissionM01.objects.exists())
        self.student.paid_until=a.ends_at+timedelta(days=2);self.student.save(update_fields=['paid_until'])
        revoke_seat(self.owner,seat.pk);self.student.refresh_from_db()
        self.assertIsNone(self.student.sponsored_until);self.assertEqual(self.student.paid_until,a.ends_at+timedelta(days=2))
        revoke_agreement(self.owner,a.pk);a.refresh_from_db();self.assertEqual(a.state,'revoked')
    @patch('accounts.sponsorship_m05.enabled',return_value=True)
    def test_mismatch_and_unverified_scope(self,_):
        self.line.signed_kobo=74999;self.line.save(update_fields=['signed_kobo'])
        with self.assertRaises(ValueError):fund(self.owner,self.agreement.pk,self.line.pk,self.bank)
        self.line.signed_kobo=75000;self.line.save(update_fields=['signed_kobo'])
        a=fund(self.owner,self.agreement.pk,self.line.pk,self.bank)
        AcademicMembership.objects.filter(user=self.student).update(verified=False)
        with self.assertRaises(ValueError):allocate(self.owner,a.pk,self.student.pk)

    @patch('accounts.sponsorship_m05.enabled',return_value=True)
    def test_prepare_renewal_without_overlapping_activation(self,_):
        from .sponsorship_m05 import renew_draft
        a=fund(self.owner,self.agreement.pk,self.line.pk,self.bank)
        draft=renew_draft(self.owner,a.pk,'RENEW-M05',1,75000,self.evidence(b'new signed terms'))
        self.assertEqual(draft.state,'draft')
        new_line=BankStatementLine.objects.create(fingerprint='b'*64,bank_reference='M05-RENEW-CREDIT',occurred_at=timezone.now(),signed_kobo=75000,imported_by=self.owner)
        with self.assertRaises(ValueError):fund(self.owner,draft.pk,new_line.pk,self.evidence(b'renew bank credit'))
        with self.assertRaises(ValueError):renew_draft(self.owner,a.pk,'RENEW-M05-2',1,75000,self.evidence(b'other signed terms'))

    @patch('accounts.sponsorship_m05.enabled',return_value=True)
    def test_r100_sponsored_ai_and_projection_revocation(self,_):
        from cwic.generation_entitlement_r99 import eligible
        a=fund(self.owner,self.agreement.pk,self.line.pk,self.bank)
        self.student.sponsored_until=a.ends_at;self.student.save(update_fields=['sponsored_until'])
        self.assertFalse(eligible(self.student));self.assertFalse(snapshot(self.student,timezone.now())['paid_access'])
        self.student.sponsored_until=None;self.student.save(update_fields=['sponsored_until'])
        seat=allocate(self.owner,a.pk,self.student.pk);self.student.refresh_from_db()
        self.assertTrue(eligible(self.student));self.assertTrue(snapshot(self.student,timezone.now())['paid_access'])
        self.sponsor.active=False;self.sponsor.save(update_fields=['active'])
        self.assertFalse(eligible(self.student));self.assertFalse(snapshot(self.student,timezone.now())['paid_access'])
        self.student.complimentary_lifetime=True;self.assertTrue(eligible(self.student))
        self.student.complimentary_lifetime=False;self.sponsor.active=True;self.sponsor.save(update_fields=['active'])
        revoke_seat(self.owner,seat.pk);self.student.refresh_from_db();self.assertFalse(eligible(self.student))
