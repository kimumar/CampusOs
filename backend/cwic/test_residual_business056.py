"""Synthetic runtime acceptance; no production data or provider traffic."""
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase,override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from accounts.models import AcademicRecord,SubscriptionPayment
from .models import GovernanceRequest,DomainEvent,PaymentReversal055k
from .entitlement_reconcile056 import preview
from .finance_health056 import diagnostics

@override_settings(CWIC_CANDIDATE_ENABLED=True,CW_TRUST_ENABLED=False,CW_MANUAL_BACKUP_ONLY=True)
class ResidualBusiness056(TestCase):
    def setUp(self):
        U=get_user_model();self.now=timezone.now()
        self.user=U.objects.create_user(email='legacy-e@example.test',email_verified=True,paid_until=self.now+timedelta(days=5))
        self.other=U.objects.create_user(email='legacy-other-e@example.test',email_verified=True,paid_until=self.now+timedelta(days=5))
        self.owner=U.objects.create_superuser(email='legacy-owner-e@example.test',password='synthetic')
        self.client=APIClient();self.client.force_authenticate(self.user)
    def record(self,user,rid):
        return AcademicRecord.objects.create(user=user,kind='course',record_id=rid,modified_at=self.now,payload={'id':rid,'updated_at':self.now.isoformat()})
    def test_pages_scoped_cursor_and_high_water(self):
        for i in range(41):self.record(self.user,str(i))
        self.record(self.other,'other')
        url='/api/v1/auth/academic-records/'
        def fetch(cursor=None):return self.client.post(url,{'records':[],'recovery_version':1,'cursor':cursor},format='json')
        page=fetch();self.assertEqual(page.status_code,200);self.assertTrue({'private','no-store'}.issubset({part.strip().lower() for part in page['Cache-Control'].split(',')}));self.assertNotIn('public',{part.strip().lower() for part in page['Cache-Control'].split(',')});self.assertEqual(len(page.data['records']),40)
        cursor=page.data['next_cursor'];self.assertTrue(cursor)
        self.record(self.user,'later')
        self.client.force_authenticate(self.other);self.assertEqual(fetch(cursor).status_code,400)
        self.client.force_authenticate(self.user);last=fetch(cursor);self.assertEqual([x['id'] for x in last.data['records']],['40']);self.assertIsNone(last.data['next_cursor'])
        self.assertEqual(fetch(cursor+'x').status_code,400)
        self.assertEqual(self.client.post(url,{'records':[{}],'recovery_version':1},format='json').status_code,400)
    def test_withdrawal_owned_pending_and_safeguarding(self):
        url='/api/v1/cwic/privacy/requests/'
        r=GovernanceRequest.objects.create(user=self.user,kind='account_deletion',detail='fixture')
        protected=GovernanceRequest.objects.create(user=self.user,kind='safeguarding',detail='fixture')
        def withdraw(pk):return self.client.post(url,{'action':'withdraw','id':pk},format='json')
        self.client.force_authenticate(self.other);self.assertEqual(withdraw(r.pk).status_code,409)
        self.client.force_authenticate(self.user);self.assertEqual(withdraw(protected.pk).status_code,409)
        self.assertEqual(withdraw(r.pk).status_code,200);self.assertEqual(withdraw(r.pk).status_code,409)
        r.refresh_from_db();self.assertEqual(r.status,'withdrawn');self.assertTrue(get_user_model().objects.filter(pk=self.user.pk,is_active=True).exists())
        self.assertEqual(DomainEvent.objects.filter(key=f'governance:withdrawn:{r.pk}').count(),1)
    def test_finance_preview_preserves_access_and_reports_missing_journal(self):
        p=SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference='synthetic-e',verified=True,verified_at=self.now-timedelta(days=25),amount_ngn=1000,service_starts_at=self.now-timedelta(days=25),service_ends_at=self.user.paid_until)
        PaymentReversal055k.objects.create(payment=p,reference='refund-e',kind='refund',amount_kobo=100000,revenue_kobo=0,deferred_kobo=100000,occurred_at=self.now,evidence_sha256='a'*64,recorded_by=self.owner)
        with self.assertRaises(PermissionError):preview(self.user,p.external_reference)
        result=preview(self.owner,p.external_reference);self.assertEqual(result['tail_evidence']['state'],'fully_reversed_tail_for_review');self.assertEqual(result['reversals'][0]['journal'],'missing')
        self.assertEqual(result['reversals'][0]['allocation'],'unmatched');self.assertFalse(result['receipt_journal_matches'])
        self.assertEqual(diagnostics()['reversal_missing_journal'],1)
        self.user.refresh_from_db();self.assertEqual(self.user.paid_until,p.service_ends_at)

    def test_linked_appeal_scoped_idempotent_and_reviewed(self):
        url='/api/v1/cwic/privacy/requests/'
        original=GovernanceRequest.objects.create(user=self.user,kind='data_access',detail='fixture',status='reviewed')
        pending=GovernanceRequest.objects.create(user=self.user,kind='data_access',detail='fixture pending')
        def appeal(pk,detail='review request'):
            return self.client.post(url,{'kind':'appeal','detail':detail,'appeal_of':pk},format='json')
        self.assertEqual(appeal(pending.pk).status_code,409)
        self.client.force_authenticate(self.other);self.assertEqual(appeal(original.pk).status_code,409)
        self.client.force_authenticate(self.user);first=appeal(original.pk);self.assertEqual(first.status_code,201)
        self.assertEqual(appeal(original.pk).data['id'],first.data['id'])
        self.assertEqual(appeal(original.pk,'different').status_code,409)
        self.assertEqual(GovernanceRequest.objects.get(pk=first.data['id']).appeal_of_id,original.pk)
        self.assertEqual(DomainEvent.objects.filter(key=f"governance:appeal:{first.data['id']}").count(),1)

    def test_selected_settlement_evidence(self):
        from .models import BankSettlement,BankSettlementPayment,BankStatementLine
        from .services import post_journal
        p=SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference='synthetic-f',verified=True,verified_at=self.now-timedelta(days=1),amount_ngn=1000,service_starts_at=self.now-timedelta(days=1),service_ends_at=self.user.paid_until)
        s=BankSettlement.objects.create(reference='settlement-f',bank_reference='bank-f',settled_at=self.now,gross_kobo=100000,fee_kobo=1000,net_kobo=99000,evidence_sha256='a'*64,recorded_by=self.owner)
        BankSettlementPayment.objects.create(settlement=s,payment=p)
        post_journal(reference=f'bank-settlement:{s.pk}',occurred_at=self.now,description='Synthetic settlement',lines=[('bank',99000,0),('processing_expense',1000,0),('provider_clearing',0,100000)])
        a=preview(self.owner,p.external_reference)['settlement_evidence']
        self.assertTrue(a['journal_matches']);self.assertTrue(a['payment_total_matches']);self.assertIsNone(a['bank_amount_matches'])
        BankStatementLine.objects.create(fingerprint='f'*64,bank_reference='bank-f',occurred_at=self.now,signed_kobo=98999,imported_by=self.owner,settlement=s)
        self.assertFalse(preview(self.owner,p.external_reference)['settlement_evidence']['bank_amount_matches'])
