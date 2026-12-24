"""Synthetic disposable ORM fixtures; require exact Django environment."""
from datetime import timedelta
from unittest.mock import patch
from django.test import override_settings
from django.utils import timezone
from cwic.models import University,JournalLine
from .models import BusinessPolicyM09,AmbassadorAppointmentM12,CommercialLeadM15,CommercialAgreementM15
from .business_rules_m09 import defaults
from .test_group_c_r66_native import GroupC66Direct
from . import campaigns_r64 as svc,commercial_advance_r66 as advance,campaign_checkout_r66 as checkout,ambassador_prize_r68 as prize

@override_settings(CW_COMMERCIAL_PAYSTACK_CHECKOUT_ENABLED=True,CW_PAYSTACK_LIVE_CHECKOUT=True,CW_SUBSCRIPTION_PROVIDER_ONLY=True,PAYSTACK_SECRET_KEY='sk_live_synthetic_fixture_not_a_secret')
class GroupC68Native(GroupC66Direct):
    def m15(self):
        now=timezone.now();u=University.objects.create(code='r68-fixture',name='Synthetic fixture university')
        policy=BusinessPolicyM09.objects.create(configuration=defaults(),effective_at=now,actor=self.owner,reason='Synthetic policy')
        ap=AmbassadorAppointmentM12.objects.create(user=self.other,university=u,role='lead',state='active',agreement_text='Synthetic',agreement_digest='a'*64,appointed_by=self.owner,policy=policy,activated_at=now,service_until=now+timedelta(days=20))
        lead=CommercialLeadM15.objects.create(appointment=ap,title='Synthetic',category='challenge',description='Synthetic',proposed_net_kobo=100000,policy=policy,rate_bps=1500,state='reviewed',reviewed_at=now,reviewed_by=self.owner)
        a=CommercialAgreementM15.objects.create(lead=lead,policy=policy,amount_kobo=100000,rate_bps=1500,contract_sha256=self.evidence('m15-contract'),signed_at=now,approved_by=self.owner)
        pkg=svc.publish_package(self.owner,'',0,'Synthetic challenge','challenge','challenges',100000,2,1,True)
        c=svc.submit(self.business,pkg.payload['identity'],'Fixture challenge','Synthetic',now+timedelta(days=1),now+timedelta(days=2),None,pkg.pk)
        cid=c.payload['identity'];c=svc.review_campaign(self.owner,cid,c.pk,'approve',a.pk,'Reviewed agreement',a.contract_sha256)
        return a,c,cid
    def test_separate_prize_and_provider_fee(self):
        a,c,cid=self.m15()
        self.assertFalse(svc.funding(c.payload)[0])
        prize.declare(self.owner,cid,20000,self.evidence('reserve-signed'),True)
        with patch('accounts.campaign_checkout_r66.initialize',return_value='https://checkout.paystack.com/synthetic'):
            checkout.start(self.business,cid,'https://example.test/commercial/')
        i=checkout.intent(cid)
        with patch('accounts.campaign_checkout_r66.verify',return_value={'reference':i.payload['reference'],'status':'success','domain':'live','amount':100000,'currency':'NGN','fees':1000,'id':68,'customer':{'email':self.business.email},'paid_at':timezone.now().isoformat()}):checkout.confirm(self.business,cid)
        b,d=self.bank(99000,'provider-net')
        with self.assertRaises(ValueError):advance.receive(self.owner,a.pk,b,d,True)
        e=advance.receive(self.owner,a.pk,b,d,True,provider=True)
        self.assertEqual(advance.state(a)['received'],100000);self.assertFalse(svc.funding(c.payload)[0])
        self.assertEqual(advance.receive(self.owner,a.pk,b,d,True,provider=True).pk,e.pk)
        b2,d2=self.bank(20000,'prize-credit');p=prize.post(self.owner,cid,'fund',b2,d2,True)
        self.assertEqual(prize.post(self.owner,cid,'fund',b2,d2,True).pk,p.pk)
        self.assertTrue(svc.funding(c.payload)[0]);self.assertFalse(a.settlements.exists())
        self.assertFalse(JournalLine.objects.filter(entry__reference=p.key,account='commercial_revenue').exists())
        JournalLine.objects.filter(entry__reference=p.key,account='bank').update(debit_kobo=19999)
        with self.assertRaises(ValueError):prize.summary(cid)

    def test_partial_provider_advance_exact_fee_and_replay(self):
        a,c,cid=self.m15()
        prize.declare(self.owner,cid,0,self.evidence('zero-reserve'),True)
        with patch('accounts.campaign_checkout_r66.initialize',return_value='https://checkout.paystack.com/synthetic'):
            checkout.start(self.business,cid,'https://example.test/commercial/')
        i=checkout.intent(cid)
        with patch('accounts.campaign_checkout_r66.verify',return_value={'reference':i.payload['reference'],'status':'success','domain':'live','amount':100000,'currency':'NGN','fees':1001,'id':69,'customer':{'email':self.business.email},'paid_at':timezone.now().isoformat()}):checkout.confirm(self.business,cid)
        first,d=self.bank(39600,'partial-one')
        e=advance.receive(self.owner,a.pk,first,d,True,provider=True,provider_gross=40000)
        self.assertEqual(e.payload['provider_fee'],400)
        self.assertEqual(advance.state(a)['received'],40000)
        self.assertFalse(svc.funding(c.payload)[0])
        self.assertEqual(advance.receive(self.owner,a.pk,first,d,True,provider=True,provider_gross=40000).pk,e.pk)
        second,d2=self.bank(59399,'partial-two')
        with self.assertRaises(ValueError):advance.receive(self.owner,a.pk,second,d2,True,provider=True,provider_gross=60001)
        e2=advance.receive(self.owner,a.pk,second,d2,True,provider=True,provider_gross=60000)
        self.assertEqual((e2.payload['provider_prior'],e2.payload['provider_fee']),(40000,601))
        self.assertEqual(advance.state(a)['received'],100000)
        self.assertTrue(svc.funding(c.payload)[0])
        self.assertFalse(a.settlements.exists())

    def test_grouped_direct_m15_and_cross_tranche_case(self):
        """Disposable real ORM assertions; no provider traffic or live accounts."""
        from cwic.models import BankMovement055m,DomainEvent,ProviderCase055l
        from . import campaign_settlement_r67 as batch,campaign_finance_r65 as finance,commercial_reversal_r68 as reversal
        self.approve();a,c,cid=self.m15();prize.declare(self.owner,cid,0,self.evidence('r72-zero-reserve'),True)
        refs={}
        for ident,pid in ((self.cid,7201),(cid,7202)):
            with patch('accounts.campaign_checkout_r66.initialize',return_value='https://checkout.paystack.com/synthetic'):
                checkout.start(self.business,ident,'https://example.test/commercial/')
            ref=checkout.intent(ident).payload['reference'];refs[ident]=ref
            with patch('accounts.campaign_checkout_r66.verify',return_value={'reference':ref,'status':'success','domain':'live','amount':200000 if ident==self.cid else 100000,'currency':'NGN','fees':2000 if ident==self.cid else 1000,'id':pid,'customer':{'email':self.business.email},'paid_at':timezone.now().isoformat()}):checkout.confirm(self.business,ident)
        b,d=self.bank(237600,'r72-group-one');raw=f'{self.cid},200000\n{cid},40000'
        e=batch.settle(self.owner,b,d,raw,True)
        self.assertEqual(batch.settle(self.owner,b,d,raw,True).pk,e.pk)
        self.assertEqual(BankMovement055m.objects.filter(statement_id=b).count(),1)
        self.assertEqual(finance.summary(self.cid)['collected'],200000);self.assertEqual(advance.state(a)['received'],40000)
        b2,d2=self.bank(59400,'r72-group-two');batch.settle(self.owner,b2,d2,f'{cid},60000',True)
        self.assertEqual(advance.state(a)['received'],100000)
        c=svc.latest('campaign',cid);svc.append('campaign',cid,{**c.payload,'state':'closed'},self.owner)
        now=timezone.now();case=ProviderCase055l.objects.create(kind='refund',provider_id='7203',event='refund.processed',event_digest='a'*64,status='review',next_due=now,snapshot={'reference':refs[cid],'gross_kobo':100000,'amount_kobo':50000,'commercial_campaign':cid,'final_review':True,'linked_dispute':False,'occurred_at':now.isoformat(),'status':'processed'})
        rows=list(advance.advance_rows(a));debit,proof=self.bank(-50000,'r72-group-case')
        allocations=f'{rows[0].pk},20000\n{rows[1].pk},30000'
        result=reversal.settle(self.owner,cid,case.pk,debit,proof,True,allocations=allocations)
        self.assertEqual(reversal.settle(self.owner,cid,case.pk,debit,proof,True,allocations=allocations).pk,result.pk)
        self.assertEqual(advance.state(a)['returned'],50000)
        self.assertEqual(BankMovement055m.objects.filter(statement_id=debit).count(),1)
        JournalLine.objects.filter(entry_id=result.payload['parts'][0]['journal'],account='provider_clearing').update(credit_kobo=19999)
        with self.assertRaises(ValueError):advance.state(a)

    def test_r73_netted_m15_whole_case(self):
        from cwic.models import ProviderCase055l,BankMovement055m
        from . import campaign_settlement_r67 as batch
        self.approve();a,c,cid=self.m15();prize.declare(self.owner,cid,0,self.evidence('r73-zero-reserve'),True)
        refs={}
        for ident,pid in ((self.cid,7301),(cid,7302)):
            with patch('accounts.campaign_checkout_r66.initialize',return_value='https://checkout.paystack.com/synthetic'):
                checkout.start(self.business,ident,'https://example.test/commercial/')
            ref=checkout.intent(ident).payload['reference'];refs[ident]=ref
            with patch('accounts.campaign_checkout_r66.verify',return_value={'reference':ref,'status':'success','domain':'live','amount':200000 if ident==self.cid else 100000,'currency':'NGN','fees':2000 if ident==self.cid else 1000,'id':pid,'customer':{'email':self.business.email},'paid_at':timezone.now().isoformat()}):checkout.confirm(self.business,ident)
        b,d=self.bank(99000,'r73-original');advance.receive(self.owner,a.pk,b,d,True,provider=True)
        c=svc.latest('campaign',cid);svc.review_campaign(self.owner,cid,c.pk,'close',reason='Reviewed final cancellation')
        now=timezone.now();case=ProviderCase055l.objects.create(kind='refund',provider_id='7303',event='refund.processed',event_digest='a'*64,status='review',next_due=now,snapshot={'reference':refs[cid],'gross_kobo':100000,'amount_kobo':25000,'commercial_campaign':cid,'final_review':True,'linked_dispute':False,'occurred_at':now.isoformat(),'status':'processed'})
        tranche=advance.advance_rows(a).get();credit,proof=self.bank(173000,'r73-adjusted');case_doc=self.evidence('r73-provider-case-report');raw=f'{case.pk},m15,{case_doc},{tranche.pk}:25000'
        snapshot={'id':7304,'gross':200000,'fee':2000,'net':173000,'deducted':25000,'transactions':{refs[self.cid]:200000}}
        args=dict(provider_batch_id=7304,netted_cases=raw,reviewed_deductions=True)
        with patch('accounts.campaign_provider_batch_r68.readback',return_value=snapshot):
            event=batch.settle(self.owner,credit,proof,f'{self.cid},200000',True,**args)
            self.assertEqual(batch.settle(self.owner,credit,proof,f'{self.cid},200000',True,**args).pk,event.pk)
        self.assertEqual(advance.state(a)['returned'],25000)
        self.assertEqual(BankMovement055m.objects.filter(statement_id=credit).count(),1)
        case.refresh_from_db();self.assertEqual(case.status,'recorded')
        with self.assertRaises(ValueError):batch.settle(self.owner,credit,proof,f'{self.cid},200000',True,provider_batch_id=7304,netted_cases='',reviewed_deductions=True)

    def test_r76_current_m15_refund_and_negative_net(self):
        from cwic.models import ProviderCase055l,BankMovement055m
        from . import campaign_settlement_r67 as batch
        a,c,cid=self.m15();prize.declare(self.owner,cid,0,self.evidence('r76-zero-reserve'),True)
        with patch('accounts.campaign_checkout_r66.initialize',return_value='https://checkout.paystack.com/synthetic'):
            checkout.start(self.business,cid,'https://example.test/commercial/')
        ref=checkout.intent(cid).payload['reference']
        with patch('accounts.campaign_checkout_r66.verify',return_value={'reference':ref,'status':'success','domain':'live','amount':100000,'currency':'NGN','fees':1000,'id':7601,'customer':{'email':self.business.email},'paid_at':timezone.now().isoformat()}):checkout.confirm(self.business,cid)
        c=svc.latest('campaign',cid);svc.review_campaign(self.owner,cid,c.pk,'close',reason='Reviewed cancellation')
        now=timezone.now();case=ProviderCase055l.objects.create(kind='refund',provider_id='7602',event='refund.processed',event_digest='a'*64,status='review',next_due=now,snapshot={'reference':ref,'gross_kobo':100000,'amount_kobo':100000,'commercial_campaign':cid,'final_review':True,'linked_dispute':False,'occurred_at':now.isoformat(),'status':'processed'})
        debit,proof=self.bank(-1000,'r76-net-debit');case_doc=self.evidence('r76-case')
        snapshot={'id':7603,'gross':100000,'fee':1000,'net':-1000,'deducted':100000,'transactions':{ref:100000}}
        args=dict(provider_batch_id=7603,netted_cases=f'{case.pk},m15,{case_doc},current',reviewed_deductions=True)
        with patch('accounts.campaign_provider_batch_r68.readback',return_value=snapshot):
            e=batch.settle(self.owner,debit,proof,f'{cid},100000',True,**args)
            self.assertEqual(batch.settle(self.owner,debit,proof,f'{cid},100000',True,**args).pk,e.pk)
        self.assertEqual(advance.state(a)['received'],100000)
        self.assertEqual(advance.state(a)['returned'],100000)
        self.assertFalse(a.settlements.exists())
        self.assertEqual(BankMovement055m.objects.filter(statement_id=debit).count(),1)
        case.refresh_from_db();self.assertEqual(case.status,'recorded')

    def test_r102_return_then_recognize_exact_residual(self):
        from cwic.models import BankMovement055m,DomainEvent
        from .commercial_collection_m15 import collect,refund
        from .commercial_audit_r67 import agreement_state
        a,c,cid=self.m15();prize.declare(self.owner,cid,0,self.evidence('r102-reserve'),True)
        b,proof=self.bank(100000,'r102-credit')
        e=advance.receive(self.owner,a.pk,b,proof,True)
        now=timezone.now();c=svc.latest('campaign',cid)
        svc.append('campaign',cid,{**c.payload,'state':'closed','ends_at':(now-timedelta(seconds=1)).isoformat()},self.owner)
        debit,d=self.bank(-25000,'r102-unearned-return')
        advance.return_advance(self.owner,e.pk,debit,d,True)
        self.assertEqual(advance.state(a)['deferred'],75000)
        delivery=self.evidence('r102-delivery')
        with self.assertRaises(ValueError):collect(self.owner,a.pk,b,delivery,proof,True,amount_kobo=100000)
        before=BankMovement055m.objects.count()
        s=collect(self.owner,a.pk,b,delivery,proof,True,amount_kobo=75000)
        self.assertEqual(collect(self.owner,a.pk,b,delivery,proof,True,amount_kobo=75000).pk,s.pk)
        self.assertEqual(BankMovement055m.objects.count(),before)
        self.assertEqual((s.amount_kobo,s.commission_kobo),(75000,11250))
        self.assertEqual(advance.state(a)['deferred'],0)
        debit2,d2=self.bank(-10000,'r102-earned-refund')
        r=refund(self.owner,s.pk,debit2,d2,True)
        self.assertEqual(r.commission_reversed_kobo,1500)
        self.assertEqual(advance.state(a)['returned'],35000)
        self.assertEqual(advance.state(a)['net_recognized'],65000)
        self.assertEqual(agreement_state(a)['gross'],75000)
        debit3,d3=self.bank(-1,'r102-after-earn')
        with self.assertRaises(ValueError):advance.return_advance(self.owner,e.pk,debit3,d3,True)
