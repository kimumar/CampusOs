from django.test import TransactionTestCase
from django.utils import timezone
from accounts.models import ProviderCreditMonthR94, ProviderCreditDayR94, StudentUser
from accounts.provider_credit_r94 import reserve, CreditDenied
from accounts.provider_credit_rules_r94 import window

class ProviderCreditR94(TransactionTestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='credit@example.test',password='test-only-secret')
        self.month,self.day=window(timezone.now())
        from accounts.infra_budget_r96 import observe_budget
        observe_budget(self.owner,actual=0,committed=0,reserved=0,projected=0,evidence='test infrastructure evidence')
    def approve(self,**kw):
        defaults=dict(provider='tavily',month=self.month,daily_limit=1,monthly_limit=2,enabled=True,zero_charge=True,evidence='test zero-charge evidence',approved_by=self.owner)
        defaults.update(kw)
        p=ProviderCreditMonthR94.objects.create(**defaults)
        from accounts.infra_budget_r96 import observe_provider
        observe_provider(self.owner,provider=p.provider,remaining=max(0,p.monthly_limit-p.consumed),hard_cap=True,evidence='test provider hard cap')
        p.refresh_from_db()
        return p
    def test_missing_and_disabled_denied(self):
        with self.assertRaises(CreditDenied):reserve('tavily')
        self.approve(enabled=False)
        with self.assertRaises(CreditDenied):reserve('tavily')
    def test_daily_denial_rolls_back_month(self):
        p=self.approve();reserve('tavily')
        with self.assertRaises(CreditDenied):reserve('tavily')
        p.refresh_from_db();self.assertEqual(p.consumed,1)
        self.assertEqual(ProviderCreditDayR94.objects.get(month=p,day=self.day).consumed,1)
    def test_monthly_denial(self):
        p=self.approve(daily_limit=2,monthly_limit=2,consumed=2)
        with self.assertRaises(CreditDenied):reserve('tavily')
        p.refresh_from_db();self.assertEqual(p.consumed,2)
    def test_no_paid_unknown_or_revoked(self):
        p=self.approve(zero_charge=False)
        with self.assertRaises(CreditDenied):reserve('tavily')
        p.zero_charge=True;p.enabled=False;p.save(update_fields=['zero_charge','enabled'])
        with self.assertRaises(CreditDenied):reserve('tavily')
    def test_no_outer_transaction(self):
        from django.db import transaction
        self.approve()
        with transaction.atomic():
            with self.assertRaises(CreditDenied):reserve('tavily')
