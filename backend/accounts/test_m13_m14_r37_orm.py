"""Synthetic database acceptance. No real provider calls or bank transfers."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from cwic.models import BankStatementLine,BankMovement055m,DomainEvent,JournalEntry
from cwic.services import post_journal,record_event
from .models import StudentUser,CommerceReceiptM01,GooglePurchaseM01,GoogleOrderM01,GoogleSettlementAllocationM01
from .google_refund_evidence_r36 import record_verified_refund
from .google_refund_accounting_r37 import reconcile_one,match_debit,KIND

@override_settings(DEBUG=False,CW_M14_FINANCIAL_CORE_ENABLED=True,CW_GOOGLE_SETTLEMENT_ENABLED=True,CW_OWNER_MFA_REQUIRED=True,CW_TRUST_REQUIRED=True,CWIC_CANDIDATE_ENABLED=True)
class RefundPrincipalR37Tests(TestCase):
    def setUp(self):
        now=timezone.now();self.bank=now-timedelta(days=30);start=self.bank-timedelta(days=1)
        self.owner=StudentUser.objects.create_superuser('r37-owner@example.test','Synthetic-Test-947!')
        self.buyer=StudentUser.objects.create_user(email='r37-buyer@example.test',email_verified=True)
        receipt=CommerceReceiptM01.objects.create(user=self.buyer,provider='google',reference='a'*64,sandbox=False)
        purchase=GooglePurchaseM01.objects.create(receipt=receipt,ciphertext='synthetic')
        self.order=GoogleOrderM01.objects.create(purchase=purchase,order_id='GPA.1234-5678-9012-34567',amount_kobo=70000,developer_net_kobo=59500,state='PROCESSED',service_start=start,service_end=start+timedelta(days=30),event_at=start)
        line=BankStatementLine.objects.create(fingerprint='b'*64,bank_reference='r37-credit',occurred_at=self.bank,signed_kobo=59500,imported_by=self.owner)
        post_journal(reference=f'google-order:{self.order.pk}',occurred_at=self.bank,description='Fixture gross receipt',lines=[('provider_clearing',70000,0),('deferred_revenue',0,70000)])
        journal=post_journal(reference=f'google-settlement:{line.pk}',occurred_at=self.bank,description='Fixture original bank credit',lines=[('bank',59500,0),('provider_clearing',0,70000),('processing_expense',10500,0)])
        self.movement=BankMovement055m.objects.create(statement=line,journal=journal,kind='google_settlement_m01',evidence_sha256='c'*64,reviewed_by=self.owner)
        self.allocation=GoogleSettlementAllocationM01.objects.create(order=self.order,movement=self.movement,gross_kobo=70000,net_kobo=59500)
        record_event(key=f'google-settlement:{line.pk}',kind='finance.google_settlement_reviewed',payload={'movement':self.movement.pk,'orders':[self.order.pk],'net_kobo':59500,'evidence':'c'*64})
    def refund(self,amount,record=True):
        self.order.refund_kobo=amount;self.order.developer_net_kobo=0;self.order.state='REFUNDED' if amount==70000 else 'PARTIALLY_REFUNDED';self.order.event_at=timezone.now()-timedelta(days=1)
        self.order.save(update_fields=['refund_kobo','developer_net_kobo','state','event_at'])
        if record:record_verified_refund(self.order)
    def test_partial_replay_and_full_refund(self):
        self.refund(21000)
        self.assertEqual(reconcile_one(self.order.pk)['posted_kobo'],21000)
        self.assertEqual(reconcile_one(self.order.pk)['posted_kobo'],0)
        self.refund(70000)
        self.assertEqual(reconcile_one(self.order.pk)['posted_kobo'],49000)
        self.assertEqual(DomainEvent.objects.filter(kind=KIND).count(),2)
        self.allocation.refresh_from_db();self.assertEqual((self.allocation.gross_kobo,self.allocation.net_kobo),(70000,59500))
    def test_unverified_and_tampered_refund_rejected(self):
        self.refund(21000,record=False)
        with self.assertRaises(ValueError):reconcile_one(self.order.pk)
        record_verified_refund(self.order);reconcile_one(self.order.pk)
        j=JournalEntry.objects.get(reference=f'google-refund-principal:{self.order.pk}:21000')
        j.lines.filter(account='provider_clearing').update(credit_kobo=20000)
        with self.assertRaises(ValueError):reconcile_one(self.order.pk)
    def test_match_actual_debit_once(self):
        self.refund(21000);reconcile_one(self.order.pk)
        event=DomainEvent.objects.get(kind=KIND)
        debit=BankStatementLine.objects.create(fingerprint='d'*64,bank_reference='r37-debit',occurred_at=timezone.now()-timedelta(hours=1),signed_kobo=-21000,imported_by=self.owner)
        with patch('cwic.finance055k.source_evidence'):
            match=match_debit(self.owner,debit.pk,[event.pk],'e'*64)
            self.assertEqual(match_debit(self.owner,debit.pk,[event.pk],'e'*64).pk,match.pk)
            other=BankStatementLine.objects.create(fingerprint='f'*64,bank_reference='r37-duplicate',occurred_at=timezone.now()-timedelta(hours=1),signed_kobo=-21000,imported_by=self.owner)
            with self.assertRaises(ValueError):match_debit(self.owner,other.pk,[event.pk],'e'*64)

    def test_replay_rejects_tampered_principal_source(self):
        self.refund(21000);reconcile_one(self.order.pk)
        event=DomainEvent.objects.get(kind=KIND)
        debit=BankStatementLine.objects.create(fingerprint='1'*64,bank_reference='r40-debit',occurred_at=timezone.now()-timedelta(hours=1),signed_kobo=-21000,imported_by=self.owner)
        with patch('cwic.finance055k.source_evidence'):
            match_debit(self.owner,debit.pk,[event.pk],'2'*64)
            JournalEntry.objects.get(reference=f'google-refund-principal:{self.order.pk}:21000').lines.filter(account='provider_clearing').update(credit_kobo=20000)
            with self.assertRaises(ValueError):match_debit(self.owner,debit.pk,[event.pk],'2'*64)

    def test_google_r45_net_credit_and_duplicate_debit(self):
        from .google_settlement_m01 import allocate
        from .google_netted_settlement_r45 import verify_posting
        from .business_reconciliation_m17 import inspect_google
        self.refund(21000);reconcile_one(self.order.pk)
        event=DomainEvent.objects.get(kind=KIND)
        now=timezone.now();start=now-timedelta(hours=2)
        buyer=StudentUser.objects.create_user(email='r45-buyer@example.test',email_verified=True)
        receipt=CommerceReceiptM01.objects.create(user=buyer,provider='google',reference='3'*64,sandbox=False)
        purchase=GooglePurchaseM01.objects.create(receipt=receipt,ciphertext='synthetic')
        order=GoogleOrderM01.objects.create(purchase=purchase,order_id='GPA.5555-5678-9012-34567',amount_kobo=70000,developer_net_kobo=59500,state='PROCESSED',service_start=start,service_end=start+timedelta(days=30),event_at=start,reconciled_at=now)
        line=BankStatementLine.objects.create(fingerprint='4'*64,bank_reference='r45-netted-credit',occurred_at=now-timedelta(hours=1),signed_kobo=38500,imported_by=self.owner)
        with patch('accounts.google_settlement_m01.source_evidence'):
            movement=allocate(self.owner,line.pk,[order.pk],'5'*64,[event.pk])
        rows=list(GoogleSettlementAllocationM01.objects.filter(movement=movement))
        self.assertEqual(verify_posting(movement,rows),21000)
        self.assertEqual(inspect_google(movement.pk)['net_kobo'],59500)
        debit=BankStatementLine.objects.create(fingerprint='6'*64,bank_reference='r45-duplicate-debit',occurred_at=now,signed_kobo=-21000,imported_by=self.owner)
        with patch('cwic.finance055k.source_evidence'),self.assertRaises(ValueError):match_debit(self.owner,debit.pk,[event.pk],'7'*64)
        DomainEvent.objects.filter(key=f'm14-google-refund-bank-item:{event.pk}').update(payload={'event':event.pk,'movement':-1})
        with self.assertRaises(ValueError):verify_posting(movement,rows)

    def test_google_r45_promotion_quote_settlement_and_refund_replay(self):
        from .models import BusinessPolicyM09,GooglePurchaseReservationM01
        from .business_rules_m09 import defaults
        from .google_promotion_r45 import CAMPAIGN,reserve_quote,bind_order,verify_discount
        from .google_price_evidence_r34 import record_price_authorization,price_authorized
        from .google_settlement_m01 import allocate
        now=timezone.now();start=now-timedelta(days=3);digest='8'*64
        policy=BusinessPolicyM09.objects.create(configuration=defaults(),effective_at=start-timedelta(days=1),actor=self.owner,reason='Synthetic Google offer')
        buyer=StudentUser.objects.create_user(email='r45-promo@example.test',email_verified=True)
        reservation=GooglePurchaseReservationM01.objects.create(user=buyer,policy=policy,offer='returning-400',intro_price_kobo=30000,monthly_price_kobo=70000,provider_readback_sha256='9'*64)
        GooglePurchaseReservationM01.objects.filter(pk=reservation.pk).update(created_at=start-timedelta(minutes=1));reservation.refresh_from_db()
        campaign=record_event(key='google-promo-campaign:returning-400',kind=CAMPAIGN,payload={'offer':'returning-400','policy':policy.pk,'base_kobo':70000,'charged_kobo':40000,'discount_kobo':30000,'budget_kobo':60000,'max_redemptions':2,'max_per_user':1,'starts_at':(start-timedelta(days=1)).isoformat(),'ends_at':(now+timedelta(days=1)).isoformat(),'catalogue_sha256':'a'*64,'actor':str(self.owner.pk),'reason':'Synthetic approved offer'})
        frozen=reserve_quote(reservation,campaign,'a'*64)
        receipt=CommerceReceiptM01.objects.create(user=buyer,provider='google',reference=digest,sandbox=False)
        purchase=GooglePurchaseM01.objects.create(receipt=receipt,ciphertext='synthetic')
        order=GoogleOrderM01.objects.create(purchase=purchase,order_id='GPA.6666-5678-9012-34567',amount_kobo=40000,developer_net_kobo=34000,state='PROCESSED',service_start=start,service_end=start+timedelta(days=30),event_at=start,reconciled_at=now)
        bind_order(order,reservation,frozen)
        reservation.state='consumed';reservation.purchase_digest=digest;reservation.save(update_fields=['state','purchase_digest'])
        record_price_authorization(order,'promotion_quote',policy_id=policy.pk,reservation_id=reservation.pk,readback_sha256='a'*64)
        self.assertTrue(price_authorized(order))
        line=BankStatementLine.objects.create(fingerprint='b1'*32,bank_reference='r45-promotion-credit',occurred_at=now-timedelta(days=2),signed_kobo=34000,imported_by=self.owner)
        with patch('accounts.google_settlement_m01.source_evidence'):
            movement=allocate(self.owner,line.pk,[order.pk],'c1'*32)
        allocation=GoogleSettlementAllocationM01.objects.get(order=order);verify_discount(order,allocation)
        order.refund_kobo=20000;order.developer_net_kobo=0;order.state='PARTIALLY_REFUNDED';order.event_at=now-timedelta(days=1)
        order.save(update_fields=['refund_kobo','developer_net_kobo','state','event_at']);record_verified_refund(order)
        self.assertEqual(reconcile_one(order.pk)['posted_kobo'],20000);verify_discount(order,allocation)
        self.assertEqual(reconcile_one(order.pk)['posted_kobo'],0)
        self.assertEqual(JournalEntry.objects.filter(reference=f'google-promo-refund:{order.pk}:15000').count(),1)
