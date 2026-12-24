from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,TransactionTestCase
from django.utils import timezone
from .models import Opportunity,OpportunityEvidence,OpportunitySource,PublicSourceCache056
from .career_visibility056 import visible,funding_data
from .discovery_service053 import discover
from .source_cache_rules056 import scope_key
from campus_gigs.safety036 import Transport,FetchError

class CareerIntegration056(TestCase):
    @patch('cwic.discovery_service053.retrieve')
    def test_hub_never_approves_leads(self,retrieve):
        now=timezone.now();source=OpportunitySource.objects.create(name='Hub',feed_url='https://example.test/hub',allowed_hosts=['example.test'],approved=True,feed_format='hub',next_due=now)
        retrieve.return_value=b'<a href="/award">University Scholarship</a><link rel="alternate" type="application/rss+xml" href="/feed">'
        result=discover();self.assertEqual(result['new'],1);self.assertEqual(result['source_leads'],1)
        lead=OpportunitySource.objects.get(feed_url='https://example.test/feed');self.assertFalse(lead.approved);self.assertEqual(lead.lead_origin,source.feed_url)
        item=Opportunity.objects.get();self.assertFalse(item.published);self.assertEqual(item.assessment.status,'review')
        self.assertEqual(discover()['processed'],0)
    def test_revoked_auto_hidden_manual_history_preserved(self):
        now=timezone.now();source=OpportunitySource.objects.create(name='Feed',feed_url='https://example.test/feed',allowed_hosts=['example.test'],approved=True,next_due=now)
        item=Opportunity.objects.create(title='Award',source_url='https://example.test/award',evidence='Synthetic',deadline=now+timedelta(days=2),verified_at=now,published=True,category='scholarship')
        OpportunityEvidence.objects.create(opportunity=item,source=source,checked_at=now,next_due=now,status='confirmed',auto_published=True,funding_status='fully_funded',funding_excerpt='Fully funded.')
        self.assertTrue(visible(now).filter(pk=item.pk).exists());self.assertEqual(funding_data(visible(now).get(pk=item.pk),now)['funding_status'],'fully_funded')
        source.approved=False;source.save();self.assertFalse(visible(now).filter(pk=item.pk).exists());self.assertTrue(Opportunity.objects.get(pk=item.pk).published)
    def test_automatic_publisher_scope_lifecycle(self):
        import json
        from .autonomous_opportunities056 import qualify,current
        from .opportunity_service054 import verify_candidates
        now=timezone.now()
        policy=[dict(domain='opportunities',publisher='Synthetic University',host='example.test',path_prefix='/awards/',permission_url='https://example.test/terms',basis='Synthetic explicit permission fixture; not a real source.',expires_at=(now+timedelta(days=30)).isoformat(),seeds=[{'url':'https://example.test/awards/hub','format':'hub'}])]
        raw=b'<a href="/awards/award">International Student Scholarship</a><link rel="alternate" type="application/rss+xml" href="/awards/feed">'
        with patch.dict('os.environ',{'CW_CAREER_PUBLISHER_GRANTS':json.dumps(policy),'CW_OPPORTUNITY_AUTO_PUBLISH':'1'}),patch('cwic.autonomous_opportunities056.robots_allows',return_value=True),patch('cwic.autonomous_opportunities056.retrieve',return_value=raw):
            self.assertEqual(qualify()['approved'],1)
            source=OpportunitySource.objects.get(feed_url='https://example.test/awards/hub');self.assertTrue(source.approved);self.assertTrue(current(source))
            with patch('cwic.discovery_service053.retrieve',return_value=raw),patch('cwic.discovery_service053.robots_allows',return_value=True):
                self.assertEqual(discover()['new'],1)
            lead=OpportunitySource.objects.get(feed_url='https://example.test/awards/feed');self.assertTrue(lead.auto_managed);self.assertFalse(lead.approved)
            page=f'<h1>International Student Scholarship</h1><p>Open to Nigerian students</p><p>Application deadline: {(now+timedelta(days=20)).date().isoformat()}</p>'.encode()
            with patch('cwic.opportunity_service054.fetch_page',return_value=page),patch('cwic.opportunity_service054.robots_allows',return_value=True):
                self.assertEqual(verify_candidates()['published'],1)
            self.assertEqual(visible().count(),1)
            assessment=OpportunityEvidence.objects.get(opportunity__source_url='https://example.test/awards/award')
            self.assertEqual(assessment.verified_permission_digest,source.permission_digest)
            OpportunityEvidence.objects.filter(pk=assessment.pk).update(verified_permission_digest='')
            self.assertEqual(visible().count(),0)
            OpportunityEvidence.objects.filter(pk=assessment.pk).update(verified_permission_digest=source.permission_digest)
            self.assertEqual(visible().count(),1)
            with patch.dict('os.environ',{'CW_CAREER_PUBLISHER_GRANTS':''}):self.assertEqual(visible().count(),0)
            source.owner_blocked=True;source.save(update_fields=['owner_blocked']);qualify();source.refresh_from_db();self.assertFalse(source.approved);self.assertEqual(visible().count(),0)

    def test_automatic_employer_grant_revocation(self):
        import json
        from campus_gigs.autonomous_feeds056 import qualify,configured
        from campus_gigs.models import JobSource,SourceEvidence037
        now=timezone.now();url='https://example.test/feed'
        policy=[dict(domain='recruitment',publisher='Synthetic Employer',host='example.test',path_prefix='/',permission_url='https://example.test/terms',basis='Synthetic explicit permission fixture; not a real source.',expires_at=(now+timedelta(days=30)).isoformat(),seeds=[{'url':url,'format':'json'}])]
        row={'source_id':'one','title':'Intern','employer':'Synthetic Employer','application_url':'https://example.test/jobs/one','location':'Remote Worldwide','_screening_description':'Entry-level role','workplace_type':'remote','deadline':''}
        with patch.dict('os.environ',{'CW_CAREER_PUBLISHER_GRANTS':json.dumps(policy)}),patch('campus_gigs.autonomous_feeds056.robots_allows',return_value=True),patch('campus_gigs.autonomous_feeds056.collect_authorized_feed',return_value={'candidates':[row],'errors':[]}):
            self.assertEqual(qualify()['approved'],1)
            s=JobSource.objects.get(base_url=url);e=SourceEvidence037.objects.get(source=s);self.assertTrue(s.enabled);self.assertTrue(configured(s,e,now))
            with patch.dict('os.environ',{'CW_CAREER_PUBLISHER_GRANTS':''}):
                self.assertFalse(configured(s,e,now));qualify();s.refresh_from_db();self.assertFalse(s.enabled)

    def test_permission_change_during_fetch_does_not_publish(self):
        from .opportunity_service054 import verify_candidates
        now=timezone.now();source=OpportunitySource.objects.create(name='Feed',feed_url='https://example.test/feed',allowed_hosts=['example.test'],approved=True,next_due=now)
        item=Opportunity.objects.create(title='University Scholarship',source_url='https://example.test/award',evidence='Synthetic',category='scholarship')
        OpportunityEvidence.objects.create(opportunity=item,source=source,checked_at=now,next_due=now,status='review')
        def fetch(*a,**kw):
            OpportunitySource.objects.filter(pk=source.pk).update(permission_digest='a'*64)
            return b'<h1>University Scholarship</h1><p>Open to Nigerian students</p><p>Applications accepted on a rolling basis</p>'
        with patch('cwic.opportunity_service054.fetch_page',side_effect=fetch):self.assertEqual(verify_candidates()['published'],0)
        item.refresh_from_db();self.assertFalse(item.published)

    def test_recruitment_grant_removed_during_probe(self):
        import json,os
        from campus_gigs.autonomous_feeds056 import qualify
        from campus_gigs.models import JobSource
        now=timezone.now();url='https://example.test/feed'
        policy=[dict(domain='recruitment',publisher='Synthetic Employer',host='example.test',path_prefix='/',permission_url='https://example.test/terms',basis='Synthetic explicit permission fixture; not a real source.',expires_at=(now+timedelta(days=30)).isoformat(),seeds=[{'url':url,'format':'json'}])]
        row={'source_id':'one','title':'Intern','employer':'Synthetic Employer','application_url':'https://example.test/jobs/one','location':'Remote Worldwide','_screening_description':'Entry-level role','workplace_type':'remote','deadline':''}
        def probe(*a,**kw):
            os.environ['CW_CAREER_PUBLISHER_GRANTS']=''
            return {'candidates':[row],'errors':[]}
        with patch.dict('os.environ',{'CW_CAREER_PUBLISHER_GRANTS':json.dumps(policy)}),patch('campus_gigs.autonomous_feeds056.robots_allows',return_value=True),patch('campus_gigs.autonomous_feeds056.collect_authorized_feed',side_effect=probe):
            self.assertEqual(qualify()['approved'],0)
            source=JobSource.objects.get(base_url=url)
            self.assertFalse(source.enabled);self.assertFalse(source.distribution_permitted)

    @patch('cwic.discovery_service053.retrieve')
    def test_m04_large_hub_continuation(self,retrieve):
        now=timezone.now();source=OpportunitySource.objects.create(name='Hub',feed_url='https://example.test/hub',allowed_hosts=['example.test'],approved=True,feed_format='hub',next_due=now)
        retrieve.return_value=''.join(f'<a href="/award/{i}">Student Scholarship {i}</a>' for i in range(130)).encode()
        first=discover();self.assertEqual(first['new'],100);self.assertEqual(first['deferred_candidates'],30)
        OpportunitySource.objects.filter(pk=source.pk).update(next_due=timezone.now())
        second=discover();self.assertEqual(second['new'],30);self.assertEqual(second['already_tracked'],100)
        self.assertEqual(Opportunity.objects.count(),130);self.assertFalse(Opportunity.objects.filter(published=True).exists())


class CareerTransportIntegration056(TransactionTestCase):
    @patch('cwic.resource_limits_r98.host_memory_percent',return_value=10)
    @patch('cwic.resource_limits_r98.pressure_scopes',return_value=[(10,1,100,1.0)])
    @patch('campus_gigs.safety036.public_ips',return_value=['8.8.8.8'])
    @patch('campus_gigs.safety036.PinnedHTTPS')
    def test_public_employer_cache_stays_in_transport(self,connection,dns,scopes,memory):
        from accounts.models import StudentUser
        from accounts.infra_budget_r96 import observe_budget
        owner=StudentUser.objects.create_superuser(email='r354-resource-owner@example.invalid')
        observe_budget(owner,actual=0,committed=0,reserved=0,projected=0,evidence='Synthetic isolated test budget; no live expenses')
        http=connection.return_value;r=http.getresponse.return_value;headers={'Content-Type':'application/json','ETag':'"one"'}
        r.getheader.side_effect=lambda k,d=None:headers.get(k,d)
        t=Transport({'example.test'},budget=4,delay=0,max_bytes=4096);url='https://example.test/feed';t.public_cache=(url,scope_key('recruitment','1',['permission']),'json')
        r.status=200;r.read1.side_effect=[b'{"jobs":[]}',b'']
        self.assertEqual(t.get(url),b'{"jobs":[]}');self.assertEqual(PublicSourceCache056.objects.count(),1)
        r.status=304;self.assertEqual(t.get(url),b'{"jobs":[]}');self.assertEqual(http.request.call_args.kwargs['headers']['If-None-Match'],'"one"')
        with self.assertRaises(FetchError):t.get('https://example.test/other')
        self.assertEqual(t.requests,3);self.assertEqual(dns.call_count,3)
        from .models import ResourceAdmissionR119
        from .optional_transport_r123 import ENVELOPE_RESERVATION
        self.assertEqual(ResourceAdmissionR119.objects.get(pk='optional-response-bytes').reserved_bytes,3*ENVELOPE_RESERVATION+4097)
        scopes.side_effect=ValueError('Effective cgroup is not visible')
        with self.assertRaises(FetchError):t.get(url)
        self.assertEqual(t.requests,3);self.assertEqual(dns.call_count,3)

