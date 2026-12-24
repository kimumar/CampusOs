"""Disposable Django tests. Synthetic funding stubs do not certify accounting or live activation."""
from datetime import timedelta
from hashlib import sha256
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from cwic.models import University,Department,AcademicUnit,AcademicMembership,FinanceAttachment
from .models import StudentUser
from . import campaigns_r64 as svc, group_d_r70 as d

@override_settings(CW_TRUST_ENABLED=False)
class GroupD70Native(TestCase):
    def setUp(self):
        stub=patch("accounts.group_f_r75.activation_ready",return_value=True);stub.start();self.addCleanup(stub.stop)
        stub=patch("accounts.group_f_r75.privacy_ready",return_value=True);stub.start();self.addCleanup(stub.stop)
        self.owner=StudentUser.objects.create_superuser(email='owner-r70@example.invalid')
        self.merchant=StudentUser.objects.create_user(email='merchant-r70@example.invalid',email_verified=True)
        self.student=StudentUser.objects.create_user(email='student-r70@example.invalid',email_verified=True)
        self.other=StudentUser.objects.create_user(email='other-r70@example.invalid',email_verified=True)
        self.uid=str(self.merchant.pk)
        self.campus=University.objects.create(code='r70-campus',name='Test campus')
        dept=Department.objects.create(code='r70-dept',name='Test department');self.unit=AcademicUnit.objects.create(university=self.campus,department=dept,faculty='Test faculty')
        for u in (self.student,self.other,self.merchant):AcademicMembership.objects.create(user=u,unit=self.unit,level='100',verified=True)
        row=svc.apply_partner(self.merchant,'Merchant','Fixture business');self.partner=svc.review_partner(self.owner,self.uid,row.pk,'approve',self.evidence('partner-verification'))
    def evidence(self,text):
        raw=text.encode();digest=sha256(raw).hexdigest();FinanceAttachment.objects.create(sha256=digest,content=raw,content_type='text/plain',size=len(raw),uploaded_by=self.owner);return digest
    def test_listing_review_deal_scope_withdrawal(self):
        r=d.listing(self.merchant,0,'Public listing','Campus','Business contact',self.campus.pk,True)
        with self.assertRaises(PermissionError):d.review_listing(self.other,self.uid,r.pk,True)
        d.review_listing(self.owner,self.uid,r.pk,True)
        expires=timezone.now()+timedelta(hours=1);offer=d.submit_deal(self.merchant,'',0,'Student deal','Discount details','Terms',expires)
        self.assertEqual(d.offers(self.student),[])
        with self.assertRaises(PermissionError):d.withdraw_deal(self.other,offer.payload['identity'],offer.pk)
        approved=d.review_deal(self.owner,offer.payload['identity'],offer.pk,'approve');self.assertEqual(len(d.offers(self.student)),1)
        with self.assertRaises(ValueError):d.review_deal(self.owner,offer.payload['identity'],offer.pk,'approve')
        d.withdraw(self.merchant);self.assertEqual(d.offers(self.student),[])
        with self.assertRaises(ValueError):d.review_listing(self.owner,self.uid,r.pk,True)
    def competition(self):
        start=timezone.now()+timedelta(hours=1);end=start+timedelta(days=1);cid='r70-synthetic-challenge'
        svc.append('campaign',cid,{'partner':self.uid,'terms':{'kind':'challenge','placement':'challenges','amount_kobo':10000,'days':1,'frequency':1},'state':'approved','title':'Fixture','copy':'Test','starts_at':start.isoformat(),'ends_at':end.isoformat(),'university':None},self.owner)
        svc.set_category(self.owner,'challenge',0,True)
        d.configure(self.owner,cid,0,kind='general_knowledge',mode='individual',maximum=10,minimum=1,limit=5,criteria='Reviewed original responses',cash=100,noncash='Book',rules_digest=self.evidence('signed-scoring-rules'),attested=True)
        return cid,start,end
    @patch('accounts.group_d_r70.enabled',return_value=True)
    @patch('accounts.group_d_r70.funding',return_value=10000)
    @patch('accounts.campaigns_r64.delivery_ready',return_value=True)
    def test_scoring_replay_ties_final_award_and_cancellation_guards(self,delivery,funding,enabled):
        cid,start,end=self.competition()
        for u in (self.student,self.other):d.join(u,cid)
        with self.assertRaises(ValueError):d.join(self.student,cid)
        with self.assertRaises(PermissionError):d.join(self.merchant,cid)
        with patch('accounts.group_d_r70.timezone.now',return_value=start+timedelta(minutes=1)):
            first=d.submit(self.student,cid,'Student original response')
            with self.assertRaises(ValueError):d.submit(self.other,cid,'student  original response')
            second=d.submit(self.other,cid,'Other original response')
        with patch('accounts.group_d_r70.timezone.now',return_value=start+timedelta(minutes=2)):
            digest=self.evidence('independently verified scoring report')
            with self.assertRaises(ValueError):d.review(self.owner,cid,first.pk,0,5,'Unverified')
            row=d.review(self.owner,cid,first.pk,0,5,'Reviewed',digest,True)
            with self.assertRaises(ValueError):d.review(self.owner,cid,first.pk,0,6,'Stale',digest,True)
            d.review(self.owner,cid,first.pk,row.pk,7,'Corrected',digest,True)
            d.review(self.owner,cid,second.pk,0,7,'Reviewed',digest,True)
            self.assertEqual(d.committed_cash(cid),500)
            c=d.campaign(cid);svc.append('campaign',cid,{**c.payload,'state':'closed'},self.owner)
        with patch('accounts.group_d_r70.timezone.now',return_value=end+timedelta(seconds=1)):
            final=d.finalize(self.owner,cid)
            self.assertEqual(set(final.payload['winners']),{str(self.student.pk),str(self.other.pk)})
            self.assertEqual(d.committed_cash(cid),200)
            d.authorize_award(cid,self.student.pk,cash=100)
            with self.assertRaises(ValueError):d.authorize_award(cid,self.student.pk,cash=101)
            with self.assertRaises(ValueError):d.authorize_award(cid,self.merchant.pk,cash=100)
            with self.assertRaises(ValueError):d.cancel(self.owner,cid,'Invalid cancellation',digest)
            from cwic.models import DomainEvent
            DomainEvent.objects.filter(pk=final.pk).update(payload={**final.payload,'cash':101})
            with self.assertRaises(ValueError):d.authorize_award(cid,self.student.pk,cash=101)
            with self.assertRaises(ValueError):d.committed_cash(cid)
    @patch('accounts.group_d_r70.funding',return_value=10000)
    def test_default_off(self,funding):
        cid,_,_=self.competition()
        with self.assertRaises(ValueError):d.join(self.student,cid)

    @patch('accounts.group_d_r70.enabled',return_value=True)
    @patch('accounts.group_d_r70.funding',return_value=10000)
    @patch('accounts.campaigns_r64.delivery_ready',return_value=True)
    def test_r100_ranked_prizes_and_manual_authority(self,delivery,funding,enabled):
        cid,start,end=self.competition();r=d.configured(cid)
        d.configure(self.owner,cid,r.pk,kind='general_knowledge',mode='individual',maximum=10,minimum=1,limit=5,criteria='Reviewed original responses; fixed rank pools',cash=0,prize_pools=[300,200,100],noncash='',rules_digest=self.evidence('signed rank prize policy'),attested=True)
        self.assertEqual(d.committed_cash(cid),600)
        for u in (self.student,self.other):d.join(u,cid)
        with patch('accounts.group_d_r70.timezone.now',return_value=start+timedelta(minutes=1)):
            first=d.submit(self.student,cid,'First original response');second=d.submit(self.other,cid,'Second original response')
            digest=self.evidence('reviewed rank score evidence')
            d.review(self.owner,cid,first.pk,0,8,'Reviewed',digest,True);d.review(self.owner,cid,second.pk,0,7,'Reviewed',digest,True)
            c=d.campaign(cid);svc.append('campaign',cid,{**c.payload,'state':'closed'},self.owner)
        with patch('accounts.group_d_r70.timezone.now',return_value=end+timedelta(seconds=1)):
            final=d.finalize(self.owner,cid)
            self.assertEqual(final.payload['cash_allocations'],{str(self.student.pk):300,str(self.other.pk):200})
            self.assertEqual(d.committed_cash(cid),500)
            d.authorize_award(cid,self.other.pk,cash=200)
            with self.assertRaises(ValueError):d.authorize_award(cid,self.other.pk,cash=300)
            from cwic.models import BankMovement055m,DomainEvent
            self.assertFalse(BankMovement055m.objects.exists())
            from .campaign_finance_r65 import AWARD as DIRECT_AWARD
            from .ambassador_prize_r68 import AWARD as COMMERCIAL_AWARD
            self.assertFalse(DomainEvent.objects.filter(kind__in=(DIRECT_AWARD,COMMERCIAL_AWARD)).exists())

    @patch('accounts.group_d_r70.enabled',return_value=True)
    @patch('accounts.group_d_r70.funding',return_value=10000)
    @patch('accounts.campaigns_r64.delivery_ready',return_value=True)
    def test_r101_timed_assessment_appeal_and_manual_settlement(self,delivery,funding,enabled):
        from . import championship_r101 as championship
        from cwic.models import BankMovement055m
        cid,start,end=self.competition()
        questions=[{'id':'q1','prompt':'First question','options':['A','B','C','D'],'correct':1,'points':5},{'id':'q2','prompt':'Second question','options':['1','2','3','4'],'correct':2,'points':5}]
        championship.configure(self.owner,cid,0,questions,900,24,0,self.evidence('reviewed assessment bank'))
        for user in (self.student,self.other):d.join(user,cid)
        with patch('accounts.group_d_r70.timezone.now',return_value=start+timedelta(minutes=1)):
            a=championship.start(self.student,cid);b=championship.start(self.other,cid)
            self.assertTrue(all('correct' not in question for question in a['questions']))
            correct={q['id']:next(o['id'] for o in q['options'] if o['text']==('B' if q['prompt']=='First question' else '3')) for q in a['questions']}
            self.assertTrue(set(correct).isdisjoint(q['id'] for q in b['questions']))
            with self.assertRaises(ValueError):championship.submit(self.other,cid,a['attempt'],correct)
            with self.assertRaises(ValueError):championship.submit(self.other,cid,b['attempt'],correct)
            self.assertTrue(championship.submit(self.student,cid,a['attempt'],correct)['submitted'])
            self.assertTrue(championship.submit(self.student,cid,a['attempt'],correct)['submitted'])
            with self.assertRaises(ValueError):championship.submit(self.student,cid,a['attempt'],{})
            self.assertIsNone(championship.student_state(cid,str(self.student.pk))['points'])
        with patch('accounts.group_d_r70.timezone.now',return_value=start+timedelta(minutes=17)):
            self.assertTrue(championship.submit(self.student,cid,a['attempt'],correct)['submitted'])
            with self.assertRaises(ValueError):championship.submit(self.student,cid,a['attempt'],{})
            with self.assertRaises(ValueError):championship.submit(self.other,cid,b['attempt'],{})
            c=d.campaign(cid);svc.append('campaign',cid,{**c.payload,'state':'closed'},self.owner)
        with patch('accounts.group_d_r70.timezone.now',return_value=end+timedelta(minutes=1)):
            appeal=championship.appeal(self.student,cid,'Please review the recorded answer')
            with self.assertRaises(ValueError):d.finalize(self.owner,cid)
        with patch('accounts.group_d_r70.timezone.now',return_value=end+timedelta(hours=25)):
            with self.assertRaises(ValueError):d.finalize(self.owner,cid)
            championship.resolve(self.owner,cid,appeal.payload['identity'],'Reviewed the immutable submitted answers',self.evidence('reviewed appeal evidence'))
            final=d.finalize(self.owner,cid)
            self.assertEqual(final.payload['winners'],[str(self.student.pk)])
            d.authorize_award(cid,self.student.pk,cash=100)
            self.assertFalse(BankMovement055m.objects.exists())
