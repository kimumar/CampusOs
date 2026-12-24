from datetime import timedelta
import hashlib
from django.test import TestCase,override_settings
from django.utils import timezone
from django.contrib.auth import get_user_model
from accounts.models import SubscriptionPayment,ReferralPartner,ReferralReward
from .models import FinanceAttachment,PaymentReversal055k,JournalLine,BankStatementLine
from .finance052 import post_verified_payment
from .finance055k import record_reversal,reward_due,reward_summary,record_adjustment
from .payout055k import confirm_bank_payout

@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=True,CW_OWNER_MFA_REQUIRED=False)
class Finance055kTests(TestCase):
    def setUp(self):
        U=get_user_model();self.owner=U.objects.create_superuser(email='owner055k@example.test',password='synthetic')
        self.user=U.objects.create_user(email='student055k@example.test',password='synthetic',email_verified=True,complimentary_lifetime=True)
        self.now=timezone.now()-timedelta(minutes=5);self.end=self.now+timedelta(days=30);self.user.paid_until=self.end;self.user.save(update_fields=['paid_until'])
        self.p=SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference='cw_'+'a'*32,amount_ngn=1000,verified=True,verified_at=self.now,service_starts_at=self.now,service_ends_at=self.end)
        partner=ReferralPartner.objects.create(name='Partner055k',university='University055k',code='k055k')
        self.r=ReferralReward.objects.create(user=self.user,partner=partner,payment=self.p,amount_ngn='200.00')
        ReferralReward.objects.filter(pk=self.r.pk).update(created_at=self.now)
        self.r.refresh_from_db()
        post_verified_payment(self.p)
        raw=b'%PDF-synthetic';self.digest=hashlib.sha256(raw).hexdigest();FinanceAttachment.objects.create(sha256=self.digest,content=raw,content_type='application/pdf',size=len(raw),uploaded_by=self.owner)
    def reverse(self,reference,amount,actor=None):
        return record_reversal(actor=actor or self.owner,payment_reference=self.p.external_reference,reference=reference,kind='refund',amount=amount,occurred_at=self.now+timedelta(minutes=2),evidence=self.digest)
    def test_reversal_idempotence_cap_and_pass(self):
        with self.assertRaises(PermissionError):self.reverse('r1',50000,self.user)
        row=self.reverse('r1',50000);self.assertEqual(row.pk,self.reverse('r1',50000).pk)
        self.assertEqual(reward_due(self.r),10000)
        self.reverse('r2',50000);self.assertEqual(PaymentReversal055k.objects.count(),2)
        self.user.refresh_from_db();self.assertEqual(self.user.paid_until,self.now);self.assertTrue(self.user.complimentary_lifetime)
        with self.assertRaises(ValueError):self.reverse('r3',1)
    def test_r194_verified_partial_history_does_not_block_tail_refund(self):
        # An earlier verified period and its partial refund must not keep a
        # later fully refunded period alive. No unrelated grant is mutated.
        previous=SubscriptionPayment.objects.create(user=self.user,plan='monthly',
            external_reference='cw_'+'b'*32,amount_ngn=1000,verified=True,
            verified_at=self.now-timedelta(days=30),service_starts_at=self.now-timedelta(days=30),service_ends_at=self.now)
        post_verified_payment(previous)
        record_reversal(actor=self.owner,payment_reference=previous.external_reference,
            reference='r194-earlier-partial',kind='refund',amount=10000,
            occurred_at=self.now+timedelta(minutes=1),evidence=self.digest)
        row=self.reverse('r194-full-tail',100000)
        self.user.refresh_from_db()
        self.assertEqual(row.entitlement_result,'tail_removed')
        self.assertEqual(self.user.paid_until,self.now)
        self.assertTrue(self.user.complimentary_lifetime)
        self.assertEqual(self.reverse('r194-full-tail',100000).pk,row.pk)

    def test_r195_interior_refund_denies_only_refunded_personal_period(self):
        from .subscription_rules055i import snapshot
        self.user.complimentary_lifetime=False
        self.user.paid_until=self.end+timedelta(days=30)
        self.user.save(update_fields=['complimentary_lifetime','paid_until'])
        future=SubscriptionPayment.objects.create(user=self.user,plan='monthly',
            external_reference='cw_'+'c'*32,amount_ngn=1000,verified=True,
            verified_at=self.now,service_starts_at=self.end,service_ends_at=self.user.paid_until)
        post_verified_payment(future)
        row=self.reverse('r195-interior-refund',100000)
        self.assertEqual(row.entitlement_result,'full_manual_review')
        self.user.refresh_from_db()
        now=timezone.now()
        self.assertEqual(self.user.paid_until,future.service_ends_at)
        self.assertFalse(snapshot(self.user,now)['paid_access'])
        self.assertTrue(snapshot(self.user,self.end)['paid_access'])
        self.user.google_paid_until=now+timedelta(days=2)
        self.user.save(update_fields=['google_paid_until'])
        self.assertEqual(snapshot(self.user,now)['paid_expires_at'],self.user.google_paid_until)
        self.user.complimentary_lifetime=True
        self.user.save(update_fields=['complimentary_lifetime'])
        self.assertTrue(snapshot(self.user,now)['lifetime'])
        self.assertEqual(self.reverse('r195-interior-refund',100000).pk,row.pk)

    def test_r196_independent_overlapping_period_survives_full_refund(self):
        from .subscription_rules055i import snapshot
        self.user.complimentary_lifetime=False
        self.user.save(update_fields=['complimentary_lifetime'])
        alternate=SubscriptionPayment.objects.create(user=self.user,plan='monthly',
            external_reference='cw_'+'d'*32,amount_ngn=1000,verified=True,
            verified_at=self.now,service_starts_at=self.now,service_ends_at=self.end)
        post_verified_payment(alternate)
        row=self.reverse('r196-overlap-refund',100000)
        self.assertEqual(row.entitlement_result,'full_manual_review')
        self.user.refresh_from_db()
        self.assertEqual(snapshot(self.user,timezone.now())['paid_expires_at'],self.end)
        self.assertEqual(self.reverse('r196-overlap-refund',100000).pk,row.pk)

    def test_reversal_replay_rejects_corrupt_journal(self):
        row=self.reverse('replay-r41',20000)
        self.assertEqual(self.reverse('replay-r41',20000).pk,row.pk)
        JournalLine.objects.filter(entry__reference=f'reversal:{row.pk}',account='provider_clearing').update(credit_kobo=19999)
        with self.assertRaises(ValueError):self.reverse('replay-r41',20000)
        self.assertEqual(PaymentReversal055k.objects.filter(payment=self.p).count(),1)
    def test_net_bank_payout(self):
        self.reverse('r1',50000)
        line=BankStatementLine.objects.create(fingerprint='b'*64,bank_reference='bank055k',occurred_at=self.now+timedelta(minutes=3),signed_kobo=-10000,imported_by=self.owner)
        args=dict(actor=self.owner,statement_id=line.pk,reference='payout055k',reward_ids=[self.r.pk],evidence=self.digest)
        match=confirm_bank_payout(**args);self.assertEqual(confirm_bank_payout(**args).pk,match.pk)
        self.r.refresh_from_db();self.assertTrue(self.r.paid_out);self.assertEqual(reward_summary(ReferralReward.objects.filter(pk=self.r.pk))['paid'],100)
    def test_classified_adjustment(self):
        data=dict(actor=self.owner,reference='a1',reason='Reviewed opening capital',evidence=self.digest,occurred_at=self.now,debit='bank',credit='owner_capital',amount=10000)
        row=record_adjustment(**data);self.assertEqual(record_adjustment(**data).pk,row.pk)
        with self.assertRaises(ValueError):record_adjustment(**(data|{'reference':'a2','credit':'partner_payable'}))

    def test_deducted_settlement(self):
        from .finance053 import match_settlement
        from .models import SettlementReversal055m
        row=self.reverse('deduction055m',20000)
        args=dict(actor=self.owner,reference='settle055m',bank_reference='bank055m',settled_at=self.now+timedelta(minutes=3),gross=100000,fee=1000,net=79000,evidence=self.digest,payment_refs=[self.p.external_reference],reversal_ids=[row.pk])
        record=match_settlement(**args);self.assertEqual(record.deduction_kobo,20000);self.assertEqual(record.pk,match_settlement(**args).pk)
        self.assertTrue(SettlementReversal055m.objects.filter(reversal=row).exists())
        line=BankStatementLine.objects.create(fingerprint='d'*64,bank_reference='separate-debit',occurred_at=self.now+timedelta(minutes=3),signed_kobo=-20000,imported_by=self.owner)
        from .bank_review055l import match_debit
        with self.assertRaises(ValueError):match_debit(actor=self.owner,statement_id=line.pk,kind='reversal',source_id=row.pk,evidence=self.digest)

    def test_late_reversal(self):
        from .models import FinanceClose,ReversalPosting055m
        boundary=self.now+timedelta(minutes=3)
        FinanceClose.objects.update_or_create(pk=1,defaults={'closed_before':boundary})
        args=dict(actor=self.owner,payment_reference=self.p.external_reference,reference='late055m',kind='refund',amount=10000,occurred_at=self.now+timedelta(minutes=2),evidence=self.digest)
        with self.assertRaises(ValueError):record_reversal(**args)
        row=record_reversal(**args,posting_at=boundary,posting_reason='Reviewed late source evidence')
        self.assertEqual(row.occurred_at,args['occurred_at']);self.assertEqual(ReversalPosting055m.objects.get(reversal=row).posting_at,boundary)
        self.assertTrue(JournalLine.objects.filter(entry__reference=f'reversal:{row.pk}',entry__occurred_at=boundary).exists())

    def test_approved_manual_payout(self):
        from .payout_approval055m import approve,confirm_manual
        reference='approved-055m';row=approve(actor=self.owner,reference=reference,partner_id=self.r.partner_id,reward_ids=[self.r.pk],recipient_code='',evidence=self.digest)
        line=BankStatementLine.objects.create(fingerprint='f'*64,bank_reference=reference,occurred_at=timezone.now(),signed_kobo=-20000,imported_by=self.owner)
        args=dict(actor=self.owner,statement_id=line.pk,reference=reference,evidence=self.digest)
        with self.assertRaises(ValueError):confirm_bank_payout(**args,reward_ids=[self.r.pk])
        result=confirm_manual(**args);self.assertEqual(result.pk,confirm_manual(**args).pk);row.refresh_from_db();self.assertEqual(row.state,'bank_matched')
