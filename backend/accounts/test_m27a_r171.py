"""Native acceptance: actual M14/M15 journal and campaign service calls on disposable DB.
Only provider I/O, deployment prerequisites and synthetic bank documents are isolated.
"""
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from unittest.mock import patch
import hashlib
from django.test import TestCase,TransactionTestCase,override_settings
from django.db import connection,close_old_connections
from django.utils import timezone
from cwic.models import ProviderCase055l, BankMovement055m, BankStatementLine, DomainEvent
from cwic.services import post_journal
from .models import (BusinessPolicyM09,AmbassadorAppointmentM12,AmbassadorServicePeriodM12,CommercialLeadM15,CommercialAgreementM15,StudentWithdrawalM01,RewardWithdrawalAllocationM14,RewardReviewCaseM14,BusinessCampaignCommissionClaimM26A,RewardLedgerEntryM14,ListingCommissionPolicyM26A)
from .business_rules_m09 import defaults
from .test_m27a_r170 import UAD01LifecycleTests
from . import campaigns_r64 as svc,campaign_finance_r65 as finance,campaign_checkout_r66 as checkout,campaign_settlement_r67 as settlement
from . import business_acquisition_m26a as acquisition,campaign_reversals_r67 as reversal,campaign_chargeback_restore_m27a as recovery
from .campaign_accounting_m27a import verified_claim_projection,require_campaign_withdrawal,agreement_projection
from .financial_core_m14 import verify_withdrawal_allocations,ledger_receivable_outstanding,record_reward_cash_return

SETTINGS=dict(CW_TRUST_ENABLED=False,DEBUG=False,CW_M15_COMMERCIAL_POSTING_ENABLED=True,CW_OWNER_MFA_REQUIRED=True,CW_TRUST_REQUIRED=True,CWIC_CANDIDATE_ENABLED=True,CW_COMMERCIAL_PAYSTACK_CHECKOUT_ENABLED=True,CW_PAYSTACK_LIVE_CHECKOUT=True,CW_SUBSCRIPTION_PROVIDER_ONLY=True,PAYSTACK_SECRET_KEY='sk_live_synthetic_fixture_not_a_secret')
class Fixture:
    evidence=UAD01LifecycleTests.evidence
    bank=UAD01LifecycleTests.bank
    def setUp(self):
        UAD01LifecycleTests.setUp(self)
        now=timezone.now();config=defaults()
        self.policy=BusinessPolicyM09.objects.create(configuration=config,effective_at=now,actor=self.owner,reason='Synthetic test policy')
        self.ap=AmbassadorAppointmentM12.objects.create(user=self.viewer,university=self.a,role='lead',state='active',agreement_text='Synthetic test agreement',agreement_digest='a'*64,appointed_by=self.owner,policy=self.policy,activated_at=now,service_until=now+timedelta(days=30))
        AmbassadorServicePeriodM12.objects.create(appointment=self.ap,starts_at=now,expires_at=now+timedelta(days=30))
    def lead(self,category,amount):
        return CommercialLeadM15.objects.create(appointment=self.ap,title='Fixture lead',category=category,description='Synthetic reviewed lead',proposed_net_kobo=amount,policy=self.policy,rate_bps=defaults()['commercial_bps'][category],state='reviewed',reviewed_at=timezone.now(),reviewed_by=self.owner)
    def direct(self):
        lead=self.lead('advertising',700000)
        acquisition.bind_advertiser(self.owner,lead.pk,self.business.pk,'synthetic-registration-171',self.evidence('r171-acquisition'),'Reviewed synthetic attribution')
        latest=ListingCommissionPolicyM26A.objects.order_by('-effective_at','-pk').first()
        acquisition.publish_listing_policy(self.owner,latest.pk if latest else 0,200000,100000,4,'Reviewed fixture policy')
        start=timezone.now()+timedelta(days=1)
        c=svc.submit(self.business,self.package.payload['identity'],'Reviewed event','Synthetic event description',start,start+timedelta(days=self.package.payload['days']),None,self.package.pk)
        self.cid=c.payload['identity'];self.total=c.payload['terms']['amount_kobo'];self.assertEqual(self.total,700000)
        proof=self.evidence('r171-invoice');finance.issue(self.owner,self.cid,c.pk,timezone.now(),proof,0,True)
        self.approved=svc.review_campaign(self.owner,self.cid,c.pk,'approve',reason='Reviewed fixture agreement',contract_digest=proof)
        with patch.object(checkout,'initialize',return_value='https://checkout.paystack.com/synthetic'):
            checkout.start(self.business,self.cid,'https://example.invalid/commercial/')
        self.ref=checkout.intent(self.cid).payload['reference']
        with patch.object(checkout,'verify',return_value={'reference':self.ref,'status':'success','domain':'live','amount':self.total,'currency':'NGN','fees':7000,'id':17101,'customer':{'email':self.business.email},'paid_at':timezone.now().isoformat()}):checkout.confirm(self.business,self.cid)
        for tag in ('first','second'):
            l,d=self.bank(346500,'r171-'+tag);batch=settlement.settle(self.owner,l,d,f'{self.cid},350000',True)
            self.assertEqual(settlement.settle(self.owner,l,d,f'{self.cid},350000',True).pk,batch.pk)
            if tag=='first':self.assertFalse(BusinessCampaignCommissionClaimM26A.objects.filter(campaign_identity=self.cid).exists())
        self.claim=BusinessCampaignCommissionClaimM26A.objects.get(campaign_identity=self.cid)
        self.assertEqual(self.claim.commission_kobo,200000)
        self.assertEqual(verified_claim_projection(self.cid)['commission_net_kobo'],200000)
        return self.claim.ledger_entry
    def chargeback(self,n,tag):
        now=timezone.now();case=ProviderCase055l.objects.create(kind='dispute',provider_id=tag,event='dispute.resolve',event_digest=hashlib.sha256(tag.encode()).hexdigest(),status='review',next_due=now,snapshot={'reference':self.ref,'gross_kobo':self.total,'amount_kobo':n,'commercial_campaign':self.cid,'final_review':True,'linked_dispute':False,'occurred_at':now.isoformat(),'status':'resolved','resolution':'merchant-accepted'})
        l,d=self.bank(-n,tag+'-debit');post=reversal.settle(self.owner,case.pk,l,d,n,'Reviewed original chargeback',True)
        self.assertEqual(reversal.settle(self.owner,case.pk,l,d,n,'Reviewed original chargeback',True).pk,post.pk)
        return post
    def restoration(self,post,n,tag):
        l,d=self.bank(n,tag+'-credit');decision=self.evidence(tag+'-decision')
        return (self.owner,self.cid,post.pk,l,decision,d,n,0,'Reviewed recovery decision',True)

@override_settings(**SETTINGS)
class LC03(Fixture,TestCase):
    def test_original_restored_repeated_reversal_and_reserved_cash(self):
        entry=self.direct();require_campaign_withdrawal(entry)
        w=StudentWithdrawalM01.objects.create(referrer=self.viewer,request_key=uuid4(),amount_kobo=100000)
        RewardWithdrawalAllocationM14.objects.create(withdrawal=w,entry=entry,amount_kobo=100000)
        verify_withdrawal_allocations(w)
        p=self.chargeback(350000,'17111');self.assertEqual(verified_claim_projection(self.cid)['commission_net_kobo'],100000)
        self.assertTrue(RewardReviewCaseM14.objects.filter(entry=entry,state='open').exists())
        args=self.restoration(p,350000,'17111-return');r=recovery.restore(*args)
        self.assertEqual(recovery.restore(*args).pk,r.pk)
        self.assertEqual(verified_claim_projection(self.cid)['commission_net_kobo'],200000)
        self.assertEqual(RewardLedgerEntryM14.objects.filter(source_type='m26a_campaign_commission_recovery',source_id=self.claim.pk).count(),1)
        with self.assertRaises(ValueError):recovery.restore(*self.restoration(p,1,'17111-over'))
        self.chargeback(700000,'17112');self.assertEqual(verified_claim_projection(self.cid)['commission_net_kobo'],0)
        with self.assertRaises(ValueError):verify_withdrawal_allocations(w)
        self.assertEqual(entry.amount_kobo,200000)
    def test_paid_exposure_and_bank_backed_cash_return(self):
        entry=self.direct();w=StudentWithdrawalM01.objects.create(referrer=self.viewer,request_key=uuid4(),amount_kobo=100000)
        RewardWithdrawalAllocationM14.objects.create(withdrawal=w,entry=entry,amount_kobo=100000)
        # Simulate a prior manual transfer using the exact existing M14 allocation journal.
        l,d=self.bank(-100000,'17121-payout');line=BankStatementLine.objects.get(pk=l)
        j=post_journal(reference=f'student-payout:{w.pk}',occurred_at=line.occurred_at,description='Synthetic confirmed manual payout',lines=verify_withdrawal_allocations(w))
        w.bank_movement=BankMovement055m.objects.create(statement=line,journal=j,kind='student_referral_payout',evidence_sha256=d,reviewed_by=self.owner);w.state='paid';w.save(update_fields=['bank_movement','state'])
        self.chargeback(700000,'17122');self.assertEqual(ledger_receivable_outstanding(entry),100000)
        self.assertEqual(verified_claim_projection(self.cid)['commission_paid_kobo'],100000)
        l,d=self.bank(100000,'17122-cash-return');r=record_reward_cash_return(self.owner,w.pk,l,d)
        self.assertEqual(record_reward_cash_return(self.owner,w.pk,l,d).pk,r.pk);self.assertEqual(ledger_receivable_outstanding(entry),0)
    def test_direct_reviewed_period_and_earned_deferred_restoration(self):
        from .listing_service_r163 import publish_listing
        from .listing_rules_r163 import aware
        self.direct();start=aware(self.approved.payload['starts_at']).replace(microsecond=0)+timedelta(seconds=1)
        with patch('django.utils.timezone.now',return_value=start):
            live=publish_listing(self.owner,self.cid,self.approved.pk,'Reviewed service publication')
        end=aware(live.payload['ends_at']);mid=start+timedelta(days=2)
        with patch('django.utils.timezone.now',return_value=mid):
            proof=self.evidence('17135-period');r=finance.post(self.owner,self.cid,'recognize_period',proof,attested=True,cutoff=mid,reason='Reviewed completed two days')
            self.assertEqual(r.payload['amount_kobo'],280000)
            self.assertEqual(finance.post(self.owner,self.cid,'recognize_period',proof,attested=True,cutoff=mid,reason='Reviewed completed two days').pk,r.pk)
            p=self.chargeback(420000,'17135');self.assertEqual(finance.summary(self.cid)['earned_refund'],280000)
        with patch('django.utils.timezone.now',return_value=end):
            svc.review_campaign(self.owner,self.cid,live.pk,'close',reason='Reviewed service completed')
            # Fee cap is 560000 before restoration; 280000 further recognition.
            first=finance.post(self.owner,self.cid,'recognize_period',self.evidence('17135-end'),attested=True,cutoff=end,reason='Reviewed remaining service')
            self.assertEqual(first.payload['amount_kobo'],280000)
            args=list(self.restoration(p,420000,'17135-return'));args[7]=280000
            recovery.restore(*args)
            proof=self.evidence('17135-restored-period');r=finance.post(self.owner,self.cid,'recognize_period',proof,attested=True,cutoff=end,reason='Reviewed restored deferred service')
            self.assertEqual(r.payload['amount_kobo'],140000)
            self.assertEqual(finance.summary(self.cid)['net_revenue'],700000)
            self.assertEqual(finance.post(self.owner,self.cid,'recognize_period',proof,attested=True,cutoff=end,reason='Reviewed restored deferred service').pk,r.pk)
    def test_nonpositive_credit_and_tampered_grouped_bank_fail_closed(self):
        entry=self.direct();p=self.chargeback(350000,'17131')
        for n in (0,-1):
            with self.assertRaises(ValueError):recovery.restore(*self.restoration(p,n,'17131-'+str(n)))
        batch=DomainEvent.objects.filter(kind=settlement.BATCH,payload__allocations__isnull=False).order_by('pk').first()
        m=BankMovement055m.objects.get(pk=batch.payload['movement']);BankStatementLine.objects.filter(pk=m.statement_id).update(signed_kobo=-1)
        with self.assertRaises(ValueError):require_campaign_withdrawal(entry)

@override_settings(**SETTINGS)
class LC03Concurrency(Fixture,TransactionTestCase):
    def test_concurrent_identical_restoration_one_journal_one_accrual(self):
        if connection.vendor!='postgresql':self.skipTest('PostgreSQL row-lock acceptance only')
        self.direct();p=self.chargeback(350000,'17141');args=self.restoration(p,350000,'17141-return')
        def run(_):
            close_old_connections()
            try:return recovery.restore(*args).pk
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(run,range(2)))
        self.assertEqual(results[0],results[1]);self.assertEqual(verified_claim_projection(self.cid)['commission_net_kobo'],200000)
        self.assertEqual(RewardLedgerEntryM14.objects.filter(source_type='m26a_campaign_commission_recovery',source_id=self.claim.pk).count(),1)

@override_settings(**SETTINGS)
class HistoricalM15(Fixture,TestCase):
    def test_actual_contract_period_and_cost_recovery_chronology(self):
        from .commercial_collection_m15 import collect,refund
        from .commercial_advance_r66 import receive
        from .cost_recovery_m15_r12 import recover
        from .commercial_audit_r67 import agreement_state
        amount=700000;lead=self.lead('advertising',amount);now=timezone.now()
        a=CommercialAgreementM15.objects.create(lead=lead,policy=self.policy,amount_kobo=amount,rate_bps=lead.rate_bps,contract_sha256=self.evidence('17151-contract'),signed_at=now,approved_by=self.owner)
        start=now+timedelta(days=1);end=start+timedelta(days=5)
        row=svc.submit(self.business,self.package.payload['identity'],'Historical fixture','Reviewed service',start,end,None,self.package.pk)
        cid=row.payload['identity'];row=svc.review_campaign(self.owner,cid,row.pk,'approve',a.pk,'Reviewed contract',a.contract_sha256)
        l,d=self.bank(amount,'17151-advance');receive(self.owner,a.pk,l,d,True)
        delivery=self.evidence('17151-delivery')
        with self.assertRaises(ValueError):collect(self.owner,a.pk,l,delivery,d,True)
        with patch('django.utils.timezone.now',return_value=end+timedelta(seconds=2)):
            svc.review_campaign(self.owner,cid,row.pk,'close',reason='Reviewed completed historical service')
            post_journal(reference='17151-tax-assessment',occurred_at=timezone.now(),description='Synthetic independently assessed tax',lines=[('tax_expense',10000,0),('tax_payable',0,10000)])
            tl,td=self.bank(-10000,'17151-tax');cl,cd=self.bank(-20000,'17151-cost')
            kwargs=dict(tax_statement_id=tl,tax_kobo=10000,tax_evidence=td,direct_cost_statement_id=cl,direct_cost_kobo=20000,direct_cost_evidence=cd)
            s=collect(self.owner,a.pk,l,delivery,d,True,**kwargs);self.assertEqual(collect(self.owner,a.pk,l,delivery,d,True,**kwargs).pk,s.pk)
            original=s.commission_kobo
            pre,preproof=self.bank(5000,'17151-pre-refund')
            with self.assertRaises(ValueError):recover(self.owner,s.pk,pre,'tax',preproof,True)
        with patch('django.utils.timezone.now',return_value=end+timedelta(seconds=4)):
            rl,rd=self.bank(-350000,'17151-refund');refund(self.owner,s.pk,rl,rd,True)
            with self.assertRaises(ValueError):recover(self.owner,s.pk,pre,'tax',preproof,True)
            tl,td=self.bank(5000,'17151-tax-recovery');cl,cd=self.bank(10000,'17151-cost-recovery')
            r=recover(self.owner,s.pk,tl,'tax',td,True);self.assertEqual(recover(self.owner,s.pk,tl,'tax',td,True).pk,r.pk)
            recover(self.owner,s.pk,cl,'direct_cost',cd,True)
            ol,od=self.bank(5001,'17151-over-tax')
            with self.assertRaises(ValueError):recover(self.owner,s.pk,ol,'tax',od,True)
            result=agreement_projection(cid,a.pk);self.assertEqual((result['net_tax_kobo'],result['net_direct_cost_kobo']),(5000,10000));self.assertFalse(result['period_review_required'])
            self.assertEqual(agreement_state(a)['tax_recovered'],5000)
            s.refresh_from_db();self.assertEqual(s.commission_kobo,original)
