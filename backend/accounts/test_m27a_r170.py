"""Staged native UAD01 lifecycle through the real shared services.
Synthetic test-only institutions and Paystack I/O; no provider traffic or payouts.
"""
import io
import tempfile
from datetime import timedelta
from unittest.mock import patch
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from cwic.models import University, AcademicMembership
from .models import StudentUser
from . import test_group_c_r65_native as fixtures
from . import campaigns_r64 as svc, campaign_finance_r65 as finance
from . import campaign_checkout_r66 as checkout, campaign_settlement_r67 as settlement
from . import listing_service_r163 as listing, campaign_delivery_r65 as delivery
from .university_preference_m27a import set_selection
from .listing_rules_r163 import aware


@override_settings(CW_TRUST_ENABLED=False, DEBUG=False,
    CW_M15_COMMERCIAL_POSTING_ENABLED=True, CW_OWNER_MFA_REQUIRED=True,
    CW_TRUST_REQUIRED=True, CWIC_CANDIDATE_ENABLED=True,
    CW_COMMERCIAL_PAYSTACK_CHECKOUT_ENABLED=True, CW_PAYSTACK_LIVE_CHECKOUT=True,
    CW_SUBSCRIPTION_PROVIDER_ONLY=True, PAYSTACK_SECRET_KEY='sk_live_synthetic_fixture_not_a_secret')
class UAD01LifecycleTests(TestCase):
    evidence = fixtures.DirectCampaignNative.evidence
    bank = fixtures.DirectCampaignNative.bank

    def setUp(self):
        self.enterContext(patch("accounts.commercial_availability_m27c.enabled",return_value=True))
        self.enterContext(patch("accounts.campaign_delivery_r65._budget",return_value=None))
        self.owner=StudentUser.objects.create_superuser(email='r170-owner@example.invalid')
        self.business=StudentUser.objects.create_user(email='r170-business@example.invalid',email_verified=True)
        self.viewer=StudentUser.objects.create_user(email='r170-viewer@example.invalid',email_verified=True)
        self.a=University.objects.create(code='r170-test-a',name='Synthetic test A')
        self.b=University.objects.create(code='r170-test-b',name='Synthetic test B')
        self.c=University.objects.create(code='r170-test-c',name='Synthetic test C')
        p=svc.apply_partner(self.business,'Synthetic business','Synthetic event organizer')
        svc.review_partner(self.owner,str(self.business.pk),p.pk,'approve',self.evidence('r170-partner'))
        directory=tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup)
        self.enterContext(override_settings(CW_AD_PRIVATE_ROOT=directory.name))
        # Release/acknowledgement prerequisites are isolated; accounting, selection,
        # creative storage, token, and targeting checks are real services.
        for name in ('accounts.group_f_r75.activation_ready','accounts.group_f_r75.privacy_ready','accounts.group_d_r70.placements_enabled','accounts.campaign_checkout_r66.checkout_configured'):
            self.enterContext(patch(name,return_value=True))
        _,rate=listing.current_rate()
        self.package=svc.publish_package(self.owner,'',0,'Fixture event','event','events',rate['amount_kobo'],rate['days'],3,True)
        svc.set_category(self.owner,'event',0,True)

    def test_grouped_checkout_publication_selection_media_and_explicit_renewal(self):
        image=io.BytesIO();Image.new('RGB',(40,40),'blue').save(image,format='PNG')
        draft=listing.save_draft(self.business,str(self.business.pk),'',0,
            {'headline':'Reviewed fixture event','description':'Fixture description'},
            {'image':SimpleUploadedFile('fixture.png',image.getvalue(),content_type='image/png')})
        start=timezone.now()+timedelta(days=1)
        row=svc.submit(self.business,self.package.payload['identity'],'','',start,start+timedelta(days=5),None,self.package.pk,
            draft_id=draft.payload['identity'],draft_revision=draft.pk,university_ids=[self.b.pk,self.a.pk,self.a.pk],university_ad=True)
        cid=row.payload['identity'];q=row.payload['university_ad_quote'];self.assertEqual(q['amount_kobo'],900000)
        proof=self.evidence('r170-contract')
        invoice=finance.issue(self.owner,cid,row.pk,timezone.now(),proof,0,True)
        approved=svc.review_campaign(self.owner,cid,row.pk,'approve',reason='Independent fixture review',contract_digest=proof)
        self.assertEqual(invoice.payload['university_ad_quote'],q)
        with patch.object(checkout,'initialize',return_value='https://checkout.paystack.com/synthetic') as initialize:
            url=checkout.start(self.business,cid,'https://example.invalid/commercial/')
            self.assertEqual(checkout.start(self.business,cid,'https://example.invalid/commercial/'),url)
            self.assertEqual(initialize.call_count,1)
        intent=checkout.intent(cid)
        with patch.object(checkout,'verify',return_value={'reference':intent.payload['reference'],'status':'success','domain':'live','amount':900000,'currency':'NGN','fees':9000,'id':17001,'customer':{'email':self.business.email},'paid_at':timezone.now().isoformat()}):
            checkout.confirm(self.business,cid)
        self.assertFalse(svc.funding(approved.payload)[0])
        line,digest=self.bank(891000,'r170-settlement')
        batch=settlement.settle(self.owner,line,digest,cid+',900000',True)
        self.assertEqual(settlement.settle(self.owner,line,digest,cid+',900000',True).pk,batch.pk)
        self.assertEqual(finance.summary(cid)['collected'],900000)
        self.assertTrue(svc.funding(approved.payload)[0])
        with patch('django.utils.timezone.now',return_value=start+timedelta(minutes=1)):
            live=listing.publish_listing(self.owner,cid,approved.pk,'Independent publication review')
            self.assertEqual(aware(live.payload['ends_at'])-aware(live.payload['starts_at']),timedelta(days=5))
            # Use canonical access decisions and actual user entitlement fields.
            self.assertEqual(delivery.serve(self.viewer,'events')['kind'],'internal_plus')
            set_selection(self.viewer,self.a.pk)
            shown=delivery.serve(self.viewer,'events');self.assertIsNotNone(shown)
            token=shown['token'];self.assertTrue(delivery.served_media(self.viewer,token,'image'))
            set_selection(self.viewer,self.b.pk);self.assertTrue(delivery.click(self.viewer,token,'events'))
            self.assertTrue(delivery.served_media(self.viewer,token,'image'))
            set_selection(self.viewer,self.c.pk);self.assertEqual(delivery.serve(self.viewer,'events')['kind'],'internal_plus')
            with self.assertRaises(ValueError):delivery.click(self.viewer,token,'events')
            with self.assertRaises(PermissionError):delivery.served_media(self.viewer,token,'image')
            set_selection(self.viewer,self.a.pk);self.viewer.paid_until=start+timedelta(days=10);self.viewer.save(update_fields=['paid_until'])
            self.assertIsNone(delivery.serve(self.viewer,'events'))
            with self.assertRaises(PermissionError):delivery.served_media(self.viewer,token,'image')
            self.viewer.paid_until=None;self.viewer.complimentary_lifetime=True;self.viewer.save(update_fields=['paid_until','complimentary_lifetime'])
            self.assertIsNone(delivery.serve(self.viewer,'events'))
            self.viewer.complimentary_lifetime=False;self.viewer.save(update_fields=['complimentary_lifetime'])
            self.assertFalse(AcademicMembership.objects.filter(user=self.viewer).exists())
        end=aware(live.payload['ends_at'])
        with patch('django.utils.timezone.now',return_value=end+timedelta(seconds=1)):
            closed=svc.review_campaign(self.owner,cid,live.pk,'close',reason='Reviewed completed term')
            self.assertFalse(svc.delivery_ready(closed.payload))
            self.assertEqual(svc.latest('campaign',cid).payload['university_ad_quote'],q)
            future=end+timedelta(days=1)
            child=svc.submit(self.business,self.package.payload['identity'],'Explicit renewed event','New reviewed term',future,future+timedelta(days=5),None,self.package.pk,renewal_of=cid,university_ids=[self.c.pk],university_ad=True)
            self.assertEqual(child.payload['renewal_of'],cid)
            self.assertEqual(child.payload['university_ad_quote']['amount_kobo'],700000)
            self.assertEqual(finance.contract(cid).payload['university_ad_quote'],q)
            self.assertIsNone(finance.contract(child.payload['identity']))
            child_id=child.payload['identity'];child_proof=self.evidence('r171-renewed-contract')
            child_invoice=finance.issue(self.owner,child_id,child.pk,timezone.now(),child_proof,0,True)
            child_approved=svc.review_campaign(self.owner,child_id,child.pk,'approve',reason='Reviewed renewed term',contract_digest=child_proof)
            with patch.object(checkout,'initialize',return_value='https://checkout.paystack.com/renewed'):
                checkout.start(self.business,child_id,'https://example.invalid/commercial/')
            child_intent=checkout.intent(child_id)
            with patch.object(checkout,'verify',return_value={'reference':child_intent.payload['reference'],'status':'success','domain':'live','amount':700000,'currency':'NGN','fees':7000,'id':17002,'customer':{'email':self.business.email},'paid_at':timezone.now().isoformat()}):
                checkout.confirm(self.business,child_id)
            child_line,child_bank=self.bank(693000,'r171-renewal-bank')
            settlement.settle(self.owner,child_line,child_bank,child_id+',700000',True)
        with patch('django.utils.timezone.now',return_value=future+timedelta(minutes=1)):
            renewed=listing.publish_listing(self.owner,child_id,child_approved.pk,'Reviewed renewed publication')
            self.assertEqual(aware(renewed.payload['ends_at'])-aware(renewed.payload['starts_at']),timedelta(days=5))
            self.assertEqual(child_invoice.payload['university_ad_quote'],renewed.payload['university_ad_quote'])
            self.assertEqual(delivery.serve(self.viewer,'events')['kind'],'internal_plus')
            set_selection(self.viewer,self.c.pk)
            shown=delivery.serve(self.viewer,'events');self.assertIsNotNone(shown)
            from cwic.models import DomainEvent
            self.assertEqual(DomainEvent.objects.get(key='campaign-served:'+shown['token']).payload['campaign'],child_id)
            self.assertFalse(AcademicMembership.objects.filter(user=self.viewer).exists())
            self.assertEqual(finance.contract(cid).payload['university_ad_quote'],q)
