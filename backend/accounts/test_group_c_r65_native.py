"""Disposable Django fixtures for direct campaign lifecycle; no external payment."""
from datetime import timedelta
import hashlib
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from cwic.models import FinanceAttachment,BankStatementLine,JournalLine
from .models import StudentUser
from . import campaigns_r64 as svc,campaign_finance_r65 as finance

@override_settings(CW_TRUST_ENABLED=False,DEBUG=False,CW_M15_COMMERCIAL_POSTING_ENABLED=True,CW_OWNER_MFA_REQUIRED=True,CW_TRUST_REQUIRED=True,CWIC_CANDIDATE_ENABLED=True)
class DirectCampaignNative(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='owner-r65@example.invalid')
        self.business=StudentUser.objects.create_user(email='business-r65@example.invalid',email_verified=True)
        self.other=StudentUser.objects.create_user(email='other-r65@example.invalid',email_verified=True)
        p=svc.apply_partner(self.business,'Fixture business','Fixture services')
        svc.review_partner(self.owner,str(self.business.pk),p.pk,'approve',self.evidence('partner'))
        from .listing_service_r163 import publish_rate
        publish_rate(self.owner,0,200000,2,'Synthetic fixture rate')
        from . import commercial_availability_m27c as availability
        revision,config=availability.current()
        availability.publish(self.owner,revision,{**config,"paid_delivery":True},"Synthetic isolated accounting fixture")
        pkg=svc.publish_package(self.owner,'',0,'Fixture campaign','event','events',200000,2,1,True)
        start=timezone.now()+timedelta(days=1)
        self.c=svc.submit(self.business,pkg.payload['identity'],'Fixture event','Reviewed fixture',start,start+timedelta(days=1),None,pkg.pk)
        self.cid=self.c.payload['identity'];self.digest=self.evidence('contract')
        self.invoice=finance.issue(self.owner,self.cid,self.c.pk,timezone.now(),self.digest,0,True)
    def evidence(self,tag):
        data=tag.encode();d=hashlib.sha256(data).hexdigest()
        FinanceAttachment.objects.create(sha256=d,content=data,content_type='text/plain',size=len(data),uploaded_by=self.owner);return d
    def bank(self,n,tag):
        d=self.evidence(tag);line=BankStatementLine.objects.create(fingerprint=d,bank_reference=tag,occurred_at=timezone.now(),signed_kobo=n,imported_by=self.owner);return line.pk,d
    def move(self,n,tag,op='receive',bucket=''):
        line,d=self.bank(n,tag)
        return finance.post(self.owner,self.cid,op,d,statement_id=line,bucket=bucket,attested=True,reason='Independent fixture')
    def test_partial_credit_and_repeat(self):
        e=self.move(40000,'first');self.assertEqual(finance.summary(self.cid)['deferred'],40000)
        from cwic.models import BankMovement055m
        m=BankMovement055m.objects.get(pk=e.payload['movement'])
        replay=finance.post(self.owner,self.cid,'receive',m.evidence_sha256,statement_id=m.statement_id,attested=True,reason='Independent fixture');self.assertEqual(e.pk,replay.pk)
        self.move(160000,'second');self.assertTrue(svc.funding(self.c.payload)[0]);self.assertFalse(svc.delivery_ready(self.c.payload))
        with self.assertRaises(ValueError):self.move(1,'over')
        JournalLine.objects.filter(entry__reference=e.key,account='bank').update(debit_kobo=39999)
        with self.assertRaises(ValueError):finance.summary(self.cid)
    def test_refund_rejected_proposal(self):
        self.move(40000,'credit');svc.review_campaign(self.owner,self.cid,self.c.pk,'reject',reason='Fixture rejection')
        self.move(-40000,'return','refund','fee');self.assertEqual(finance.summary(self.cid)['deferred'],0)
        with self.assertRaises(ValueError):self.move(-1,'over-return','refund','fee')
    def test_direct_approval_and_access_isolation(self):
        with self.assertRaises(PermissionError):finance.issue(self.other,self.cid,self.c.pk,timezone.now(),self.digest,0,True)
        c=svc.review_campaign(self.owner,self.cid,self.c.pk,'approve',reason='Verified fixture',contract_digest=self.digest)
        self.assertEqual(c.payload['state'],'approved');self.assertFalse(svc.funding(c.payload)[0]);self.assertEqual(svc.rows('campaign',partner_id=str(self.other.pk)),[])
