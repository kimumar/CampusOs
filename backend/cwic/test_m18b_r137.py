"""Native M18B Django/DRF integration; run on the accepted project environment."""
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from django.urls import reverse
from .models import Opportunity, OpportunityEvidence, OpportunitySource, OpportunityApplication
from .career_visibility056 import visible
from .views import opportunity_catalogue, opportunity_detail_data
from .community052 import application_data
from .completion055 import opportunity_match_data
from .ecosystem055n import recommendation_data
from .assistant_contract_r136 import Authority, ContractDenied, deterministic

@override_settings(CWIC_CANDIDATE_ENABLED=True,CW_OPPORTUNITIES_ENABLED=True,CW_TRUST_ENABLED=False,SESSION_COOKIE_SECURE=True,CSRF_COOKIE_SECURE=True)
class M18B(TestCase):
    def setUp(self):
        self.now=timezone.now();U=get_user_model()
        self.free=U.objects.create_user(email='r137-free@example.test',email_verified=True)
        self.paid=U.objects.create_user(email='r137-paid@example.test',email_verified=True,paid_until=self.now+timedelta(days=2))
        self.other=U.objects.create_user(email='r137-other@example.test',email_verified=True,complimentary_lifetime=True)
        self.source=OpportunitySource.objects.create(name='Synthetic official source',feed_url='https://example.test/feed',allowed_hosts=['example.test'],approved=True,next_due=self.now)
        self.item=Opportunity.objects.create(title='Synthetic Student Scholarship',source_url='https://example.test/award',evidence='Synthetic fixture',verified_at=self.now,deadline=self.now+timedelta(days=4),published=True,category='scholarship')
        self.ev=OpportunityEvidence.objects.create(opportunity=self.item,source=self.source,status='confirmed',checked_at=self.now,next_due=self.now,content_sha256='a'*64,auto_published=True)
        self.addCleanup(patch.stopall)
        patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False).start()
        patch('accounts.student_opportunities_r137.pending_required',return_value=False).start()
        patch('rest_framework.throttling.UserRateThrottle.allow_request',return_value=True).start()
    def request(self,user,**kwargs):return SimpleNamespace(user=user,query_params={},method='GET',**kwargs)
    def test_free_all_shared_reads_and_writes(self):
        r=self.request(self.free)
        for response in (opportunity_catalogue(r),opportunity_detail_data(r,self.item.pk),application_data(r),opportunity_match_data(r,self.item.pk),recommendation_data(r)):
            self.assertEqual(response.status_code,403);self.assertNotIn(self.item.title,str(response.data))
        with self.assertRaises(ContractDenied):deterministic('career.opportunities.read',{'query':'Scholarship'},Authority(str(self.free.pk),'r',frozenset({'opportunities'})),Authority(str(self.free.pk),'r',frozenset({'opportunities'})),user=self.free)
    def test_plus_catalogue_and_adapter_same_item(self):
        r=self.request(self.paid);payload=opportunity_catalogue(r).data['results'];self.assertEqual(payload[0]['id'],self.item.pk)
        a=Authority(str(self.paid.pk),'r',frozenset({'opportunities'}))
        self.assertEqual(deterministic('career.opportunities.read',{'query':'Scholarship'},a,a,user=self.paid)['results'],payload)
        self.paid.paid_until=self.now-timedelta(seconds=1);self.paid.save(update_fields=['paid_until'])
        with self.assertRaises(ContractDenied):deterministic('career.opportunities.read',{'query':'Scholarship'},a,a,user=self.paid)
    def test_expiry_stale_and_source_revocation(self):
        self.assertTrue(visible(self.now).filter(pk=self.item.pk).exists())
        for status in ('review','excluded','owner_blocked'):
            OpportunityEvidence.objects.filter(pk=self.ev.pk).update(status=status)
            self.assertFalse(visible(self.now).filter(pk=self.item.pk).exists())
        OpportunityEvidence.objects.filter(pk=self.ev.pk).update(status='confirmed',checked_at=self.now+timedelta(seconds=1))
        self.assertFalse(visible(self.now).filter(pk=self.item.pk).exists())
        OpportunityEvidence.objects.filter(pk=self.ev.pk).update(checked_at=self.now-timedelta(days=8))
        self.assertFalse(visible(self.now).filter(pk=self.item.pk).exists())
        OpportunityEvidence.objects.filter(pk=self.ev.pk).update(checked_at=self.now)
        OpportunitySource.objects.filter(pk=self.source.pk).update(owner_blocked=True)
        self.assertFalse(visible(self.now).filter(pk=self.item.pk).exists())
        OpportunitySource.objects.filter(pk=self.source.pk).update(owner_blocked=False)
        Opportunity.objects.filter(pk=self.item.pk).update(owner_blocked_r137=True)
        self.assertFalse(visible(self.now).filter(pk=self.item.pk).exists())
    def test_browser_free_and_plus_and_saved_isolation(self):
        url=reverse('cw_student_opportunities_r137');detail=reverse('cw_student_opportunity_detail_r137',args=[self.item.pk]);track=reverse('cw_student_opportunity_track_r137',args=[self.item.pk])
        self.client.force_login(self.free)
        for path in (url,url+'?mode=saved',url+'?mode=recommended',detail):
            res=self.client.get(path,secure=True);self.assertEqual(res.status_code,403);self.assertNotContains(res,self.item.title,status_code=403)
        self.assertEqual(self.client.post(track,{'status':'saved'},secure=True).status_code,403)
        self.client.force_login(self.paid);res=self.client.get(url,secure=True)
        self.assertContains(res,self.item.title);self.assertIn('no-store',res['Cache-Control']);self.assertContains(self.client.get(detail,secure=True),self.item.title)
        self.assertEqual(self.client.post(track,{'status':'saved','account_marker':'forged'},secure=True).status_code,403)
        marker=res.context['form_marker'];self.assertEqual(self.client.post(track,{'status':'saved','account_marker':marker},secure=True).status_code,302)
        self.assertTrue(OpportunityApplication.objects.filter(user=self.paid,opportunity=self.item).exists())
        self.client.force_login(self.other);self.assertNotContains(self.client.get(url+'?mode=saved',secure=True),self.item.title)
        self.assertEqual(self.client.post(track,{'status':'saved','account_marker':marker},secure=True).status_code,403)
    def test_worker_owner_block_and_retry(self):
        from .opportunity_service054 import verify_candidates
        Opportunity.objects.filter(pk=self.item.pk).update(owner_blocked_r137=True)
        with patch('cwic.opportunity_service054.fetch_page') as fetch:
            self.assertEqual(verify_candidates()['checked'],0);fetch.assert_not_called()
        Opportunity.objects.filter(pk=self.item.pk).update(owner_blocked_r137=False)
        with patch('cwic.opportunity_service054.fetch_page',side_effect=TimeoutError):self.assertEqual(verify_candidates()['failed'],1)
        self.ev.refresh_from_db();self.assertGreater(self.ev.next_due,self.now);self.assertEqual(self.ev.failures,1)

    def test_configured_source_revocation(self):
        import json
        from .career_pipeline_m04 import CONFIGURED_FEED_ORIGIN
        from .autonomous_opportunities056 import current
        OpportunitySource.objects.filter(pk=self.source.pk).update(lead_origin=CONFIGURED_FEED_ORIGIN,feed_format='json')
        self.source.refresh_from_db()
        config=json.dumps([{'url':self.source.feed_url,'hosts':self.source.allowed_hosts}])
        with patch.dict('os.environ',{'CW_OPPORTUNITY_FEEDS':config}):
            self.assertTrue(current(self.source,self.item.source_url));self.assertTrue(visible(self.now).filter(pk=self.item.pk).exists())
        with patch.dict('os.environ',{'CW_OPPORTUNITY_FEEDS':'[]'}):
            self.assertFalse(current(self.source,self.item.source_url));self.assertFalse(visible(self.now).filter(pk=self.item.pk).exists())
