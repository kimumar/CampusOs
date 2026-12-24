"""Native integration fixtures: current quote, private drafts and funded start."""
from datetime import timedelta
import hashlib
from cwic.models import FinanceAttachment
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone
from .models import StudentUser
from . import campaigns_r64 as svc, listing_service_r163 as listing
from .listing_rules_r163 import aware

@override_settings(CW_TRUST_ENABLED=False, DEBUG=False)
class ListingNative(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='owner-r163@example.invalid')
        self.business=StudentUser.objects.create_user(email='business-r163@example.invalid',email_verified=True)
        self.other=StudentUser.objects.create_user(email='other-r163@example.invalid',email_verified=True)
        p=svc.apply_partner(self.business,'Fixture business','Fixture services')
        evidence=b'Fixture approval';digest=hashlib.sha256(evidence).hexdigest()
        FinanceAttachment.objects.create(sha256=digest,content=evidence,content_type='text/plain',size=len(evidence),uploaded_by=self.owner)
        svc.review_partner(self.owner,str(self.business.pk),p.pk,'approve',digest)
        self.pkg=svc.publish_package(self.owner,'',0,'Fixture event','event','events',700000,5,1,True)
    def test_rate_revision_and_draft_ownership(self):
        self.assertTrue(listing.package_current(self.pkg))
        with self.assertRaises(PermissionError):listing.publish_rate(self.other,0,800000,5,'Denied')
        draft=listing.save_draft(self.business,str(self.business.pk),'',0,{}, {})
        with self.assertRaises(PermissionError):listing.save_draft(self.other,str(self.business.pk),draft.payload['identity'],draft.pk,{}, {})
        with self.assertRaises(ValueError):listing.draft_for_submit(self.business,draft.payload['identity'],draft.pk)
        draft=listing.save_draft(self.business,str(self.business.pk),draft.payload['identity'],draft.pk,{'headline':'Event'}, {})
        now=timezone.now()+timedelta(days=1)
        c=svc.submit(self.business,self.pkg.payload['identity'],'','',now,now+timedelta(days=5),None,self.pkg.pk,draft_id=draft.payload['identity'],draft_revision=draft.pk)
        with self.assertRaises(PermissionError):listing.draft_for_submit(self.business,draft.payload['identity'],svc.latest('listing_draft',draft.payload['identity']).pk)
        rate=listing.publish_rate(self.owner,0,800000,6,'New quote')
        self.assertFalse(listing.package_current(self.pkg));self.assertEqual(c.payload['terms']['amount_kobo'],700000)
        with self.assertRaises(ValueError):listing.publish_rate(self.owner,0,900000,5,'Stale')
        with self.assertRaises(ValueError):svc.submit(self.business,self.pkg.payload['identity'],'Event','Review',now,now+timedelta(days=5),None,self.pkg.pk)
        self.assertEqual(rate.payload['days'],6)
    def test_delayed_publication_and_renewal(self):
        start=timezone.now()+timedelta(days=1)
        c=svc.submit(self.business,self.pkg.payload['identity'],'Event','Reviewed',start,start+timedelta(days=5),None,self.pkg.pk)
        partner=svc.latest('partner',str(self.business.pk))
        c=svc.append('campaign',c.payload['identity'],{**c.payload,'state':'approved','partner_revision':partner.pk},self.owner)
        svc.append('switch','event',{'enabled':True},self.owner)
        now=start+timedelta(days=7)
        with patch('accounts.listing_service_r163.timezone.now',return_value=now),patch.object(svc,'funding',return_value=(False,0,0)):
            with self.assertRaises(ValueError):listing.publish_listing(self.owner,c.payload['identity'],c.pk,'Unfunded')
        with patch('accounts.listing_service_r163.timezone.now',return_value=now),patch.object(svc,'funding',return_value=(True,700000,0)):
            live=listing.publish_listing(self.owner,c.payload['identity'],c.pk,'Funded')
            self.assertEqual(aware(live.payload['ends_at'])-aware(live.payload['starts_at']),timedelta(days=5))
            with self.assertRaises(ValueError):listing.publish_listing(self.owner,c.payload['identity'],live.pk,'Duplicate')
        closed=svc.append('campaign',live.payload['identity'],{**live.payload,'state':'closed'},self.owner)
        future=aware(live.payload['ends_at'])+timedelta(days=1)
        child=svc.submit(self.business,self.pkg.payload['identity'],'Event renewal','Reviewed',future,future+timedelta(days=5),None,self.pkg.pk,renewal_of=closed.payload['identity'])
        self.assertEqual(child.payload['renewal_of'],closed.payload['identity'])
        with self.assertRaises(ValueError):svc.submit(self.business,self.pkg.payload['identity'],'Event renewal','Reviewed',future,future+timedelta(days=5),None,self.pkg.pk,renewal_of=closed.payload['identity'])
