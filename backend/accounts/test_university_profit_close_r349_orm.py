"""Isolated ORM acceptance; does not register any real methodology or activate payouts."""
from datetime import datetime
from zoneinfo import ZoneInfo
from django.test import TestCase, override_settings
from .models import StudentUser, RewardLedgerEntryM14
from .financial_core_m14 import create_accrual
from .university_profit_close_r349 import close_month, CATEGORY
from cwic.models import JournalEntry, DomainEvent

@override_settings(DEBUG=False,CW_M14_FINANCIAL_CORE_ENABLED=True,CW_OWNER_MFA_REQUIRED=True,
                   CW_TRUST_REQUIRED=True,CWIC_CANDIDATE_ENABLED=True,CW_UNIVERSITY_MONTHLY_PROFIT_ENABLED=True)
class MonthlyProfitDisabledTests(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser('owner-r349@example.test','TestOnly-Password-947!')
    def test_flag_alone_never_activates(self):
        from unittest.mock import patch
        start=datetime(2025,2,1,tzinfo=ZoneInfo("Africa/Lagos"));end=datetime(2025,3,1,tzinfo=ZoneInfo("Africa/Lagos"))
        before=(JournalEntry.objects.count(),RewardLedgerEntryM14.objects.count(),DomainEvent.objects.count())
        # Isolate the owner's lock check; still exercise production method gate and transaction.
        with patch('accounts.university_profit_close_r349.owner'):
            with self.assertRaisesRegex(ValueError,'methodology and activation'):
                close_month(self.owner,start,end,'a'*64,'b'*64,0,'Synthetic blocked close',True)
        self.assertEqual(before,(JournalEntry.objects.count(),RewardLedgerEntryM14.objects.count(),DomainEvent.objects.count()))
    def test_direct_detached_category_cannot_mint_liability(self):
        before=JournalEntry.objects.count()
        with self.assertRaisesRegex(ValueError,'Canonical held monthly'):
            create_accrual(category=CATEGORY,beneficiary=self.owner,source_key='detached-r349',source_type='test',source_id=1,amount_kobo=100)
        self.assertEqual(JournalEntry.objects.count(),before)
        self.assertFalse(RewardLedgerEntryM14.objects.filter(category=CATEGORY).exists())
