"""M26A Django/ORM integration tests; execute with the project's Django test runner."""
import hashlib
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.test import TestCase, SimpleTestCase, TransactionTestCase
from django.utils import timezone
from django.db import connection, close_old_connections
from rest_framework.test import APIClient
from cwic.models import DomainEvent, FinanceAttachment, University
from .models import (
    StudentUser, AmbassadorAppointmentM12, AmbassadorServicePeriodM12,
    CommercialLeadM15, BusinessAcquisitionM26A, BusinessAcquisitionAccountM26A,
    BusinessCampaignCommissionClaimM26A, ListingCommissionPolicyM26A,
    RewardLedgerEntryM14, RewardLedgerReversalM14,
)
from .business_acquisition_m26a import bind_advertiser, bind_advertiser_alias, same_verified_business, process_campaign_settlement, reconcile_campaign_refund, process_campaign_settlement_safely, reconcile_campaign_refund_safely, current_listing_policy, publish_listing_policy, campaign_commissions_for, _post_claim
from .financial_core_rules_m14 import add_months


class M26ABase(TestCase):
    def setUp(self):
        now = timezone.now()
        self.owner = StudentUser.objects.create_user(
            email='m26a-owner@example.test', password='StrongTest123!',
            is_active=True, email_verified=True, is_staff=True, is_superuser=True,
        )
        self.ambassador = StudentUser.objects.create_user(
            email='m26a-ambassador@example.test', password='StrongTest123!',
            is_active=True, email_verified=True,
        )
        self.advertiser = StudentUser.objects.create_user(
            email='m26a-advertiser@example.test', password='StrongTest123!',
            is_active=True, email_verified=True,
        )
        self.alias_advertiser = StudentUser.objects.create_user(
            email='m26a-advertiser-alias@example.test', password='StrongTest123!',
            is_active=True, email_verified=True,
        )
        self.university = University.objects.create(code='m26a-test', name='M26A Test University')
        self.appointment = AmbassadorAppointmentM12.objects.create(
            user=self.ambassador, university=self.university, role='lead', state='active',
            agreement_text='M26A test appointment', agreement_digest='a' * 64,
            appointed_by=self.owner, accepted_at=now - timedelta(days=2),
            activated_at=now - timedelta(days=2), service_until=now + timedelta(days=30),
        )
        AmbassadorServicePeriodM12.objects.create(
            appointment=self.appointment, starts_at=now - timedelta(days=2),
            expires_at=now + timedelta(days=30),
        )
        self.lead = self.make_lead(self.appointment, 'advertising')
        self.make_partner(self.advertiser)
        self.make_partner(self.alias_advertiser)
        self.evidence = self.make_evidence(b'm26a owner reviewed advertiser identity')

    def make_lead(self, appointment, category):
        lead = CommercialLeadM15.objects.create(
            appointment=appointment, title='Verified advertiser acquisition',
            category=category, description='Owner-reviewed M26A acquisition evidence',
            proposed_net_kobo=900000, rate_bps=1500, state='reviewed',
            reviewed_at=timezone.now(), reviewed_by=self.owner,
        )
        return lead

    def make_partner(self, account):
        DomainEvent.objects.create(
            key=f'm26a-partner:{account.pk}', kind='business.commercial_r64.partner',
            payload={'identity': str(account.pk), 'name': 'M26A Test Advertiser', 'state': 'approved'},
        )

    def make_evidence(self, content):
        digest = hashlib.sha256(content).hexdigest()
        return FinanceAttachment.objects.create(
            sha256=digest, content=content, content_type='text/plain',
            size=len(content), uploaded_by=self.owner,
        )

    def bind_initial(self):
        return bind_advertiser(
            self.owner, self.lead.pk, self.advertiser.pk,
            'M26A-OPAQUE-BUSINESS-0001', self.evidence.sha256,
            'Owner verified the advertiser and acquisition evidence.',
        )


class M26AAttributionTests(M26ABase):
    def test_owner_binds_one_business_and_adds_verified_alias_without_reset(self):
        first = self.bind_initial()
        self.assertEqual(first.acquisition.appointment_id, self.appointment.pk)
        alias_evidence = self.make_evidence(b'm26a owner verified alias account')
        second = bind_advertiser_alias(
            self.owner, first.acquisition_id, self.alias_advertiser.pk,
            alias_evidence.sha256,
            'Owner verified the second advertiser account as the same business.',
        )
        self.assertEqual(first.acquisition_id, second.acquisition_id)
        self.assertTrue(same_verified_business(self.advertiser.pk, self.alias_advertiser.pk))
        self.assertEqual(BusinessAcquisitionAccountM26A.objects.filter(acquisition=first.acquisition).count(), 2)

    def test_conflicting_ambassador_for_same_identity_is_rejected(self):
        self.bind_initial()
        other_user = StudentUser.objects.create_user(
            email='m26a-other-ambassador@example.test', password='StrongTest123!',
            is_active=True, email_verified=True,
        )
        other_appointment = AmbassadorAppointmentM12.objects.create(
            user=other_user, university=self.university, role='growth', state='active',
            agreement_text='Other appointment', agreement_digest='b' * 64,
            appointed_by=self.owner, accepted_at=timezone.now(),
        )
        now = timezone.now()
        AmbassadorServicePeriodM12.objects.create(
            appointment=other_appointment, starts_at=now - timedelta(days=1),
            expires_at=now + timedelta(days=30),
        )
        other_lead = self.make_lead(other_appointment, 'advertising')
        third_advertiser = StudentUser.objects.create_user(
            email='m26a-third-advertiser@example.test', password='StrongTest123!',
            is_active=True, email_verified=True,
        )
        self.make_partner(third_advertiser)
        evidence = self.make_evidence(b'm26a conflicting owner evidence')
        result = bind_advertiser(
            self.owner, other_lead.pk, third_advertiser.pk,
            'M26A-OPAQUE-BUSINESS-0001', evidence.sha256,
            'Conflicting acquiring ambassador must be reviewed.',
        )
        self.assertTrue(result['review_required'])
        self.assertFalse(BusinessAcquisitionAccountM26A.objects.filter(advertiser=third_advertiser).exists())
        self.assertTrue(DomainEvent.objects.filter(kind='business.m26a_business_identity_attribution_conflict').exists())


class M26ACommissionSettlementTests(M26ABase):
    def setUp(self):
        super().setUp()
        self.binding = self.bind_initial()
        ListingCommissionPolicyM26A.objects.get_or_create(
            pk=1, defaults={
                'initial_kobo': 200000, 'renewal_kobo': 100000,
                'renewal_limit': 4, 'effective_at': timezone.now() - timedelta(days=1),
                'actor': None, 'reason': 'R152 test default',
            },
        )

    def _process(self, identity, event_id, kind, university_id, settled_at, renewal_of=None, gross=700000, partner_id=None, policy_version='R166-window'):
        row = SimpleNamespace(
            pk=event_id,
            payload={
                'identity': identity, 'partner': str(partner_id or self.advertiser.pk),
                'terms': {'kind': kind}, 'university': university_id,
                'renewal_of': renewal_of, 'agreement': None,
            },
        )
        invoice = SimpleNamespace(pk=event_id + 1000, payload={'campaign': identity, 'total_kobo': gross})
        first_campaign_created = self.lead.created_at + timedelta(minutes=1)
        with patch('accounts.business_acquisition_m26a._campaign_settlement', return_value=(row, invoice, settled_at, first_campaign_created)), \
             patch('accounts.business_acquisition_m26a._post_claim'), \
             patch('accounts.business_acquisition_m26a.university_ad_policy_version',return_value=policy_version):
            return process_campaign_settlement(identity)

    def test_lc02_initial_four_renewals_then_zero_and_idempotent(self):
        now = timezone.now()
        first = self._process('m26a-listing-1', 101, 'campus_business', self.university.pk, now)
        self.assertEqual((first.ordinal, first.commission_kobo, first.reason), (1, 200000, 'initial'))
        previous = first
        for ordinal in range(2, 6):
            claim = self._process(
                f'm26a-listing-{ordinal}', 100 + ordinal, 'campus_business', self.university.pk,
                now + timedelta(days=ordinal), previous.campaign_identity,
            )
            self.assertEqual((claim.ordinal, claim.commission_kobo, claim.reason), (ordinal, 100000, 'renewal'))
            previous = claim
        exhausted = self._process(
            'm26a-listing-6', 106, 'campus_business', self.university.pk,
            now + timedelta(days=6), previous.campaign_identity,
        )
        self.assertEqual((exhausted.ordinal, exhausted.commission_kobo, exhausted.reason), (6, 0, 'cap_exhausted'))
        duplicate = self._process(
            'm26a-listing-6', 106, 'campus_business', self.university.pk,
            now + timedelta(days=6), previous.campaign_identity,
        )
        self.assertEqual(duplicate.pk, exhausted.pk)
        self.assertEqual(BusinessCampaignCommissionClaimM26A.objects.filter(product_type='listing').count(), 6)

    def test_new_listing_cannot_reset_existing_lc02_sequence(self):
        now = timezone.now()
        first = self._process('m26a-listing-root', 151, 'campus_business', self.university.pk, now)
        self.assertEqual(first.commission_kobo, 200000)
        new_listing = self._process(
            'm26a-listing-new-unlinked', 152, 'campus_business', self.university.pk,
            now + timedelta(days=10), renewal_of=None,
        )
        self.assertIsNone(new_listing)

    def test_prior_paid_campaign_history_blocks_a_new_initial_commission(self):
        now = timezone.now()
        with patch('accounts.business_acquisition_m26a._has_prior_paid_product_campaign', return_value=True):
            claim = self._process('m26a-listing-existing-advertiser', 153, 'campus_business', self.university.pk, now)
        self.assertIsNone(claim)
        self.assertFalse(BusinessCampaignCommissionClaimM26A.objects.filter(campaign_identity='m26a-listing-existing-advertiser').exists())

    def test_r173_initial_and_four_explicit_renewals_no_calendar_expiry(self):
        now=timezone.now()
        previous=None
        for ordinal in range(1,7):
            claim=self._process(f'r173-uad-{ordinal}',600+ordinal,'event',self.university.pk,
                now+timedelta(days=ordinal*150),previous.campaign_identity if previous else None,
                policy_version='R173-count-v3')
            self.assertEqual(claim.ordinal,ordinal)
            self.assertEqual(claim.commission_kobo,[200000,175000,175000,175000,175000,0][ordinal-1])
            self.assertIsNone(claim.window_start);self.assertIsNone(claim.window_end)
            previous=claim
        self.assertIsNone(self._process('r173-uad-reset',699,'event',self.university.pk,now+timedelta(days=1000),policy_version='R173-count-v3'))

    def test_uad02_historical_initial_zero_then_25_percent_within_four_months(self):
        now = timezone.now()
        first = self._process('m26a-ad-1', 201, 'event', self.university.pk, now)
        self.assertEqual((first.ordinal, first.commission_kobo, first.reason), (1, 0, 'initial'))
        alias_evidence = self.make_evidence(b'm26a university advertising alias verification')
        bind_advertiser_alias(
            self.owner, self.binding.acquisition_id, self.alias_advertiser.pk,
            alias_evidence.sha256, 'Verified advertiser account alias for university targeting renewal.',
        )
        second_university = University.objects.create(code='m26a-test-2', name='M26A Second University')
        renewal = self._process(
            'm26a-ad-2', 202, 'event', second_university.pk,
            now + timedelta(days=30), first.campaign_identity, partner_id=self.alias_advertiser.pk,
        )
        self.assertEqual((renewal.ordinal, renewal.commission_kobo, renewal.reason), (2, 175000, 'renewal'))
        self.assertEqual(renewal.window_end, add_months(now, 4))

    def test_uad02_expired_renewal_has_zero_commission(self):
        now = timezone.now()
        first = self._process('m26a-ad-exp-1', 301, 'event', self.university.pk, now)
        expired = self._process(
            'm26a-ad-exp-2', 302, 'event', self.university.pk,
            add_months(now, 4), first.campaign_identity,
        )
        self.assertEqual((expired.commission_kobo, expired.reason), (0, 'window_expired'))


    def test_university_targeting_change_starts_uad02_window_without_resetting_listing_sequence(self):
        now = timezone.now()
        first_listing = self._process('m26a-event-general', 311, 'event', None, now)
        self.assertEqual((first_listing.product_type, first_listing.commission_kobo), ('listing', 200000))
        first_targeted = self._process(
            'm26a-event-targeted', 312, 'event', self.university.pk,
            now + timedelta(days=5), first_listing.campaign_identity,
        )
        self.assertEqual((first_targeted.product_type, first_targeted.ordinal, first_targeted.commission_kobo, first_targeted.reason),
                         ('university_ad', 1, 0, 'initial'))
        second_targeted = self._process(
            'm26a-event-targeted-renewal', 313, 'event', self.university.pk,
            now + timedelta(days=35), first_targeted.campaign_identity,
        )
        self.assertEqual((second_targeted.product_type, second_targeted.ordinal, second_targeted.commission_kobo),
                         ('university_ad', 2, 175000))

    def test_removing_university_target_starts_lc02_sequence_only_if_no_prior_listing_claim(self):
        now = timezone.now()
        first_targeted = self._process('m26a-event-targeted-root', 321, 'event', self.university.pk, now)
        self.assertEqual(first_targeted.commission_kobo, 0)
        first_listing = self._process(
            'm26a-event-general-renewal', 322, 'event', None,
            now + timedelta(days=5), first_targeted.campaign_identity,
        )
        self.assertEqual((first_listing.product_type, first_listing.ordinal, first_listing.commission_kobo),
                         ('listing', 1, 200000))


    def test_listing_policy_blank_effective_time_uses_current_time(self):
        current = current_listing_policy(timezone.now())
        updated = publish_listing_policy(
            self.owner, current.pk, 180000, 90000, 4,
            'Immediate approved LC02 policy revision.', None,
        )
        self.assertGreaterEqual(updated.effective_at, current.effective_at)
        self.assertEqual(current_listing_policy(updated.effective_at + timedelta(seconds=1)).pk, updated.pk)

    def test_listing_policy_versions_are_prospective_and_bounded_r176(self):
        current = current_listing_policy(timezone.now())
        future = timezone.now() + timedelta(days=2)
        updated = publish_listing_policy(
            self.owner, current.pk, 150000, 75000, 3,
            'Prospective approved LC02 test revision.', future,
        )
        self.assertEqual(current_listing_policy(timezone.now()).pk, current.pk)
        self.assertEqual(current_listing_policy(future + timedelta(seconds=1)).pk, updated.pk)
        with self.assertRaises(ValueError):
            publish_listing_policy(
                self.owner, updated.pk, 150000, 75000, 121,
                'Renewal cap above R176 configurable safety maximum.', future + timedelta(days=1),
            )

    def test_claim_accrues_through_existing_m14_reward_ledger(self):
        now = timezone.now()
        claim = self._process('m26a-ad-ledger', 501, 'event', self.university.pk, now)
        claim.commission_kobo = 175000
        claim.reason = 'renewal'
        claim.save(update_fields=['commission_kobo','reason'])
        entry = RewardLedgerEntryM14.objects.create(
            category='commercial_commission', beneficiary=self.ambassador,
            source_key='m26a-test-accrual-entry', source_type='m26a_campaign_commission',
            source_id=claim.pk, amount_kobo=175000, appointment=self.appointment,
            university=self.university, cash_eligible=False, metadata={'test': True},
        )
        with patch('accounts.financial_core_m14.create_accrual', return_value=entry) as accrue, \
             patch('accounts.policy_invalidation_m09_r33.programme_ready', return_value=False):
            _post_claim(claim, self.binding.acquisition)
        claim.refresh_from_db()
        self.assertEqual(claim.ledger_entry_id, entry.pk)
        self.assertEqual(accrue.call_args.kwargs['category'], 'commercial_commission')
        self.assertEqual(accrue.call_args.kwargs['source_key'], f'm26a-campaign-commission:{claim.pk}')
        self.assertEqual(accrue.call_args.kwargs['amount_kobo'], 175000)
        self.assertEqual(accrue.call_args.kwargs['window_start'], claim.window_start)
        self.assertEqual(accrue.call_args.kwargs['window_end'], claim.window_end)

    def test_chargeback_reversal_restores_commission_and_later_refund_can_reverse_again(self):
        now = timezone.now()
        claim = self._process('m26a-chargeback-cycle', 601, 'event', self.university.pk, now)
        claim.commission_kobo = 175000
        claim.reason = 'renewal'
        claim.save(update_fields=['commission_kobo','reason'])
        original = RewardLedgerEntryM14.objects.create(
            category='commercial_commission', beneficiary=self.ambassador,
            source_key='m26a-chargeback-original', source_type='m26a_campaign_commission',
            source_id=claim.pk, amount_kobo=175000, appointment=self.appointment,
            university=self.university, cash_eligible=True, metadata={'test': True},
        )
        claim.ledger_entry = original
        claim.save(update_fields=['ledger_entry'])
        RewardLedgerReversalM14.objects.create(
            entry=original, source_key='m26a-chargeback-initial-reversal',
            amount_kobo=50000, reason='Verified partial chargeback',
        )
        from . import campaign_finance_r65 as finance
        posting = DomainEvent.objects.create(
            kind=finance.POSTING, key='m26a-chargeback-reversal-posting',
            payload={'campaign': claim.campaign_identity, 'operation': 'provider_refund_reversal'},
        )
        def create_recovery(**kwargs):
            # The actual ledger service consumes occurred_at for the journal, not the reward row.
            self.assertIsNotNone(kwargs.pop("occurred_at"))
            return RewardLedgerEntryM14.objects.create(**kwargs)
        with patch('accounts.campaign_finance_r65.summary', return_value={'returned': 0}), \
             patch('accounts.financial_core_m14.create_accrual', side_effect=create_recovery) as accrue, \
             patch('accounts.policy_invalidation_m09_r33.programme_ready', return_value=True):
            restored = reconcile_campaign_refund(claim.campaign_identity)
            repeated = reconcile_campaign_refund(claim.campaign_identity)
        self.assertEqual(restored.source_type, 'm26a_campaign_commission_recovery')
        self.assertIsNone(repeated)
        self.assertEqual(accrue.call_count, 1)
        self.assertEqual(accrue.call_args.kwargs['amount_kobo'], 50000)
        self.assertIn(str(posting.pk), accrue.call_args.kwargs['source_key'])
        projection = campaign_commissions_for(self.ambassador)
        self.assertEqual(projection[0]['net_commission_kobo'], 175000)
        next_posting = DomainEvent.objects.create(
            kind=finance.POSTING, key='m26a-chargeback-followup-refund',
            payload={'campaign': claim.campaign_identity, 'operation': 'provider_refund'},
        )
        with patch('accounts.campaign_finance_r65.summary', return_value={'returned': 200000}), \
             patch('accounts.financial_core_m14.reverse_accrual') as reverse_again:
            reverse_again.return_value = SimpleNamespace(pk=88)
            reversed_again = reconcile_campaign_refund(claim.campaign_identity)
        self.assertEqual(reversed_again.pk, 88)
        self.assertEqual(reverse_again.call_args.args[1], 50000)
        self.assertIn(str(next_posting.pk), reverse_again.call_args.kwargs['source_key'])

    def test_refund_reversal_is_proportional_and_uses_existing_m14_service(self):
        now = timezone.now()
        claim = self._process('m26a-ad-refund', 401, 'event', self.university.pk, now)
        entry = RewardLedgerEntryM14.objects.create(
            category='commercial_commission', beneficiary=self.ambassador,
            source_key='m26a-test-ledger-entry', source_type='m26a_campaign_commission',
            source_id=claim.pk, amount_kobo=175000, appointment=self.appointment,
            university=self.university, cash_eligible=False, metadata={'test': True},
        )
        claim.ledger_entry = entry
        claim.commission_kobo = 175000
        claim.gross_kobo = 700000
        claim.save(update_fields=['ledger_entry', 'commission_kobo', 'gross_kobo'])
        from . import campaign_finance_r65 as finance
        DomainEvent.objects.create(
            kind=finance.POSTING, key='m26a-partial-refund-posting',
            payload={'campaign': claim.campaign_identity, 'operation': 'provider_refund'},
        )
        with patch('accounts.campaign_finance_r65.summary', return_value={'returned': 350000}), \
             patch('accounts.financial_core_m14.reverse_accrual') as reverse:
            reverse.return_value = SimpleNamespace(pk=99)
            result = reconcile_campaign_refund('m26a-ad-refund')
        self.assertEqual(result.pk, 99)
        self.assertEqual(reverse.call_args.args[1], 87500)


class M26AAmbassadorCentreAccessTests(TestCase):
    def setUp(self):
        self.student = StudentUser.objects.create_user(
            email='m26a-non-designated@example.test', password='StrongTest123!',
            is_active=True, email_verified=True,
        )

    def test_non_designated_browser_page_is_application_only(self):
        from django.test import Client
        from django.urls import reverse
        client = Client()
        client.force_login(self.student)
        response = client.get(reverse('cw_student_ambassador_m12'))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context['is_designated'])
        self.assertContains(response, 'Ambassador Programme')
        self.assertNotContains(response, 'Your verified rewards')
        self.assertNotIn('campaign_commissions', response.context['data'])

    def test_non_designated_api_never_returns_ambassador_financial_payload(self):
        client = APIClient()
        client.force_authenticate(self.student)
        response = client.get('/api/v1/auth/growth/ambassadors/')
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('reward_wallet', response.data)
        self.assertNotIn('campaign_commissions', response.data)
        self.assertNotIn('commercial_liability', response.data)

    def test_non_designated_direct_centre_api_access_is_forbidden(self):
        client = APIClient()
        client.force_authenticate(self.student)
        response = client.get('/api/v1/auth/growth/ambassadors/?centre=1')
        self.assertEqual(response.status_code, 403)


class M26ASafeSettlementWrapperTests(SimpleTestCase):
    def test_commission_processing_exception_does_not_escape_payment_hook(self):
        with patch('accounts.business_acquisition_m26a.process_campaign_settlement', side_effect=ValueError('test')) as process, \
             patch('accounts.business_acquisition_m26a._audit_once') as audit_once:
            result = process_campaign_settlement_safely('m26a-safe-campaign')
        self.assertIsNone(result)
        process.assert_called_once_with('m26a-safe-campaign')
        audit_once.assert_called_once()

    def test_commission_reversal_exception_does_not_escape_refund_hook(self):
        with patch('accounts.business_acquisition_m26a.reconcile_campaign_refund', side_effect=ValueError('test')) as reverse, \
             patch('accounts.business_acquisition_m26a._audit_once') as audit_once:
            result = reconcile_campaign_refund_safely('m26a-safe-refund')
        self.assertIsNone(result)
        reverse.assert_called_once_with('m26a-safe-refund')
        audit_once.assert_called_once()


@skipUnless(connection.vendor == 'postgresql', 'PostgreSQL row-lock concurrency acceptance only')
class M26AConcurrentSettlementTests(TransactionTestCase):
    # Seed migrations populate university IDs; this test does not depend on sequence values.
    reset_sequences = False

    def test_duplicate_concurrent_settlement_creates_one_claim(self):
        now = timezone.now()
        owner = StudentUser.objects.create_user(
            email='m26a-concurrency-owner@example.test', password='StrongTest123!',
            is_active=True, email_verified=True, is_staff=True, is_superuser=True,
        )
        ambassador = StudentUser.objects.create_user(
            email='m26a-concurrency-ambassador@example.test', password='StrongTest123!',
            is_active=True, email_verified=True,
        )
        advertiser = StudentUser.objects.create_user(
            email='m26a-concurrency-advertiser@example.test', password='StrongTest123!',
            is_active=True, email_verified=True,
        )
        university = University.objects.create(code='m26a-concurrency', name='M26A Concurrency University')
        appointment = AmbassadorAppointmentM12.objects.create(
            user=ambassador, university=university, role='lead', state='active',
            agreement_text='M26A concurrency appointment', agreement_digest='c' * 64,
            appointed_by=owner, accepted_at=now - timedelta(days=2),
            activated_at=now - timedelta(days=2), service_until=now + timedelta(days=30),
        )
        AmbassadorServicePeriodM12.objects.create(
            appointment=appointment, starts_at=now - timedelta(days=2),
            expires_at=now + timedelta(days=30),
        )
        lead = CommercialLeadM15.objects.create(
            appointment=appointment, title='Concurrency acquisition', category='campus_business',
            description='Owner-reviewed concurrent settlement test', proposed_net_kobo=900000,
            rate_bps=1000, state='reviewed', reviewed_at=now, reviewed_by=owner,
        )
        DomainEvent.objects.create(
            key=f'm26a-concurrency-partner:{advertiser.pk}', kind='business.commercial_r64.partner',
            payload={'identity': str(advertiser.pk), 'name': 'Concurrency Advertiser', 'state': 'approved'},
        )
        evidence_bytes = b'm26a concurrency owner identity evidence'
        evidence = FinanceAttachment.objects.create(
            sha256=hashlib.sha256(evidence_bytes).hexdigest(), content=evidence_bytes,
            content_type='text/plain', size=len(evidence_bytes), uploaded_by=owner,
        )
        bind_advertiser(
            owner, lead.pk, advertiser.pk, 'M26A-CONCURRENCY-BUSINESS-0001',
            evidence.sha256, 'Owner verified concurrency advertiser identity.',
        )
        ListingCommissionPolicyM26A.objects.get_or_create(
            pk=1, defaults={'initial_kobo': 200000, 'renewal_kobo': 100000,
                'renewal_limit': 4, 'effective_at': now - timedelta(days=1),
                'actor': None, 'reason': 'R152 concurrency test default'},
        )
        identity = 'm26a-concurrent-settlement-0001'
        row = SimpleNamespace(pk=9001, payload={
            'identity': identity, 'partner': str(advertiser.pk),
            'terms': {'kind': 'campus_business'}, 'university': university.pk,
            'renewal_of': None, 'agreement': None,
        })
        invoice = SimpleNamespace(pk=9002, payload={'campaign': identity, 'total_kobo': 700000})
        settled_at = timezone.now()
        campaign_created_at = lead.created_at + timedelta(minutes=1)
        barrier = Barrier(2)

        def verified_settlement(_identity):
            return row, invoice, settled_at, campaign_created_at

        def worker():
            close_old_connections()
            try:
                # Both callers race before the transaction takes the global finance lock.
                barrier.wait(timeout=15)
                return process_campaign_settlement(identity)
            finally:
                # Each worker owns a thread-local database connection. Release it before test teardown.
                connection.close()

        with patch('accounts.business_acquisition_m26a._campaign_settlement', side_effect=verified_settlement), \
             patch('accounts.business_acquisition_m26a._post_claim'):
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: worker(), range(2)))

        self.assertTrue(all(result is not None for result in results))
        self.assertEqual(results[0].pk, results[1].pk)
        self.assertEqual(
            BusinessCampaignCommissionClaimM26A.objects.filter(campaign_identity=identity).count(), 1,
        )
