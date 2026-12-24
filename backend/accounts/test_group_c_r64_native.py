"""Isolated native acceptance fixtures. No live financial or provider actions."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone
from .models import StudentUser, SubscriptionPayment, CommerceReceiptM01
from .paid_referrer_r64 import personally_paid, qualifying_referrer
from . import campaigns_r64 as svc

@override_settings(CW_TRUST_ENABLED=False)
class GroupCNative(TestCase):
    def setUp(self):
        stub=patch("accounts.group_f_r75.activation_ready",return_value=True);stub.start();self.addCleanup(stub.stop)
        self.owner=StudentUser.objects.create_superuser(email='owner-r64@example.test',password='Synthetic-only-000!')
        self.a=StudentUser.objects.create_user(email='a-r64@example.test',email_verified=True)
        self.b=StudentUser.objects.create_user(email='b-r64@example.test',email_verified=True)
    def test_complimentary_and_paid_until_without_evidence(self):
        self.a.complimentary_lifetime=True;self.a.paid_until=timezone.now()+timedelta(days=20)
        self.a.save(update_fields=['complimentary_lifetime','paid_until'])
        self.assertFalse(personally_paid(self.a))
        with override_settings(DEBUG=False):
            self.assertFalse(qualifying_referrer(self.a,None,'all'))
            self.assertFalse(qualifying_referrer(self.a,None,'plus'))
    def test_live_vs_sandbox_receipt(self):
        now=timezone.now();end=now+timedelta(days=20)
        self.a.paid_until=end;self.a.save(update_fields=['paid_until'])
        p=SubscriptionPayment.objects.create(user=self.a,plan='monthly',external_reference='r64-payment',amount_ngn=700,verified=True,verified_at=now,service_starts_at=now-timedelta(days=1),service_ends_at=end)
        row=CommerceReceiptM01.objects.create(user=self.a,payment=p,provider='paystack',reference=p.external_reference,sandbox=True,amount_kobo=70000,expires_at=end)
        self.assertFalse(personally_paid(self.a))
        row.sandbox=False;row.save(update_fields=['sandbox']);self.assertTrue(personally_paid(self.a))
    def test_owner_and_partner_isolation(self):
        a=svc.apply_partner(self.a,'A business','Student services')
        with self.assertRaises(PermissionError):svc.review_partner(self.b,str(self.a.pk),a.pk,'approve','x')
        with patch('cwic.finance055k.source_evidence'):
            svc.review_partner(self.owner,str(self.a.pk),a.pk,'approve','a'*64)
        from .listing_service_r163 import publish_rate
        publish_rate(self.owner,0,300000,5,'Synthetic fixture rate')
        from .commercial_availability_m27c import publish,current
        revision,config=current();publish(self.owner,revision,{**config,'paid_delivery':True},'Synthetic approved fixture')
        pkg=svc.publish_package(self.owner,'',0,'Events','event','events',300000,5,1,True)
        now=timezone.now()+timedelta(days=1)
        c=svc.submit(self.a,pkg.payload['identity'],'Event','Student event',now,now+timedelta(days=2),None,pkg.pk)
        self.assertFalse(svc.delivery_ready(c.payload,now))
        self.assertEqual(svc.rows('campaign',partner_id=str(self.b.pk)),[])
        with self.assertRaises(PermissionError):svc.submit(self.b,pkg.payload['identity'],'Event','Student event',now,now+timedelta(days=2),None,pkg.pk)
        with self.assertRaises(ValueError):svc.review_campaign(self.owner,c.payload['identity'],c.pk,'approve',None,'Reviewed')
    def test_stale_revision_and_disabled_default(self):
        self.assertIsNone(svc.latest('switch','event'))
        row=svc.set_category(self.owner,'event',0,True)
        with self.assertRaises(ValueError):svc.set_category(self.owner,'event',0,False)
        self.assertTrue(svc.latest('switch','event').payload['enabled'])
        svc.set_category(self.owner,'event',row.pk,False)
        self.assertFalse(svc.latest('switch','event').payload['enabled'])
