"""Portable M18B regression: actual contracts, bounded candidate/evidence rules and adapter control flow.
ORM/browser integration is in cwic.test_m18b_r137 (native acceptance).
"""
import sys, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, patch
from cwic.assistant_contract_r136 import Authority, ContractDenied, deterministic
from cwic.career_assistant_r137 import read_career, MAX_RESULTS
from cwic.career_pipeline_m04 import prioritize_candidates, catalogue_filters
from cwic.opportunity_rules054 import assess
ROOT=Path(__file__).resolve().parents[1]
def read(name):return (ROOT/name).read_text(encoding='utf-8')
def module(name,**members):
    result=ModuleType(name)
    result.__dict__.update(members)
    return result

class CareerR137(unittest.TestCase):
    def setUp(self):
        self.authority=Authority('a','revision1',frozenset({'gigs','opportunities'}))
        self.free=Authority('a','revision1',frozenset({'guidance'}))
    def test_free_and_forged_authority_never_reach_adapter_query(self):
        for tool in ('career.gigs.read','career.opportunities.read'):
            for a,c in ((self.free,self.free),(self.authority,self.free),(self.authority,Authority('b','revision1',self.authority.features)),(self.authority,Authority('a','revision2',self.authority.features))):
                with self.subTest(tool=tool,a=a,c=c),self.assertRaises(ContractDenied):
                    deterministic(tool,{'query':'scholarship'},a,c,user=None)
    def test_current_database_permission_precedes_query(self):
        user=MagicMock();user.pk='a';user.is_authenticated=True
        # Actual adapter re-reads authority using the authenticated account's model manager.
        class Student:
            objects=MagicMock()
            pk='a';is_authenticated=True
        fresh=Student();Student.objects.filter.return_value.first.return_value=fresh
        allowed=MagicMock(return_value=False)
        gate=module('accounts.remote_enforcement_m11_r36',permits_feature_content=allowed)
        with patch("accounts.assessment_guard_r147.active",return_value=False), patch.dict(sys.modules,{'accounts.remote_enforcement_m11_r36':gate}):
            for tool in ('career.gigs.read','career.opportunities.read'):
                with self.assertRaises(ContractDenied):read_career(tool,{'query':'scholarship'},self.authority,self.authority,user=fresh)
            self.assertEqual(allowed.call_count,2)
            Student.objects.filter.assert_called_with(pk='a',is_active=True,email_verified=True,is_staff=False,is_superuser=False)
            fresh.pk='b'
            with self.assertRaises(ContractDenied):read_career('career.gigs.read',{'query':'scholarship'},self.authority,self.authority,user=fresh)
            self.assertEqual(allowed.call_count,2)
    def test_bounded_opportunity_adapter_and_revocation(self):
        class Student:
            objects=MagicMock()
            pk='a';is_authenticated=True
        user=Student();Student.objects.filter.return_value.first.return_value=user
        allowed=MagicMock(return_value=True)
        q=MagicMock();q.filter.return_value=q;q.select_related.return_value=q;q.order_by.return_value=q
        records=[SimpleNamespace(pk=i,title='Scholarship') for i in range(40)]
        q.__getitem__.side_effect=lambda s:records[s]
        visible=MagicMock(return_value=q);now=datetime.now(timezone.utc)
        mods={'accounts.remote_enforcement_m11_r36':module('accounts.remote_enforcement_m11_r36',permits_feature_content=allowed),'django.utils':module('django.utils',timezone=SimpleNamespace(now=lambda:now)),'cwic.career_visibility056':module('cwic.career_visibility056',visible=visible),'cwic.views':module('cwic.views',opportunity_payload=lambda o,n:{'id':o.pk,'title':o.title})}
        with patch("accounts.assessment_guard_r147.active",return_value=False), patch.dict(sys.modules,mods):
            result=deterministic('career.opportunities.read',{'query':'  Scholarship  '},self.authority,self.authority,user=user)
            self.assertFalse(result['generated']);self.assertEqual(len(result['results']),MAX_RESULTS)
            q.__getitem__.assert_called_with(slice(None,MAX_RESULTS,None));q.filter.assert_called_with(title__icontains='Scholarship')
            self.assertEqual(allowed.call_count,2)
            allowed.side_effect=[True,False]
            with self.assertRaises(ContractDenied):deterministic('career.opportunities.read',{'query':'Scholarship'},self.authority,self.authority,user=user)
    def test_configured_feed_scope_validation(self):
        import json
        from cwic.career_pipeline_m04 import configured_feeds,current_configured_feeds
        url='https://example.test/feed';record={'url':url,'hosts':['example.test']}
        self.assertEqual(configured_feeds(json.dumps([record])),{url:['example.test']})
        for bad in ([record,record],[{'url':url,'hosts':['other.test']}],[{'url':'http://example.test/feed','hosts':['example.test']}],{}):
            with self.assertRaises(ValueError):configured_feeds(json.dumps(bad))
        with patch.dict('os.environ',{'CW_OPPORTUNITY_FEEDS':json.dumps([record])}):self.assertIn(url,current_configured_feeds())
        with patch.dict('os.environ',{'CW_OPPORTUNITY_FEEDS':''}):self.assertEqual(current_configured_feeds(),{})
    def test_gigs_adapter_bounded_authorized_query(self):
        class Student:
            objects=MagicMock()
            pk='a';is_authenticated=True
        user=Student();Student.objects.filter.return_value.first.return_value=user
        allowed=MagicMock(return_value=True)
        rows=[{'id':i,'title':'Graduate intern','source_evidence':'must not leak'} for i in range(30)]
        catalogue=MagicMock(return_value=SimpleNamespace(status_code=200,data={'results':rows,'refresh_notice':'Verify source'}))
        now=datetime.now(timezone.utc)
        mods={'accounts.remote_enforcement_m11_r36':module('accounts.remote_enforcement_m11_r36',permits_feature_content=allowed),'django.utils':module('django.utils',timezone=SimpleNamespace(now=lambda:now)),'campus_gigs.views':module('campus_gigs.views',catalogue=catalogue)}
        with patch("accounts.assessment_guard_r147.active",return_value=False), patch.dict(sys.modules,mods):
            result=deterministic('career.gigs.read',{'query':'intern'},self.authority,self.authority,user=user)
            request=catalogue.call_args.args[0]
            self.assertIs(request.user,user);self.assertEqual(request.query_params,{'section':'recommended','q':'intern'});self.assertEqual(catalogue.call_args.kwargs,{'assistant_limit':MAX_RESULTS})
            self.assertEqual(len(result['results']),MAX_RESULTS)
            self.assertNotIn('source_evidence',result['results'][0]);self.assertEqual(allowed.call_count,2)
            allowed.side_effect=[True,False]
            with self.assertRaises(ContractDenied):deterministic('career.gigs.read',{'query':'intern'},self.authority,self.authority,user=user)
    def test_tool_bounds(self):
        for query in ('','x'*101,'bad\x00query'):
            with self.assertRaises(ContractDenied):deterministic('career.opportunities.read',{'query':query},self.authority,self.authority)
        self.assertEqual(catalogue_filters('  student   award  ','scholarship'),('student award','scholarship'))
        with self.assertRaises(ValueError):catalogue_filters('award','fake')
    def test_candidate_dedupe_and_scope(self):
        a='https://example.com/award/1';b='https://example.com/award/2';c='https://other.test/award/3'
        rows=[{'source_url':a+'?utm_source=abc','title':'A'},{'source_url':a,'title':'duplicate'},{'source_url':b,'title':'B'},{'source_url':c,'title':'C'}]
        scope=lambda url:url.startswith('https://example.com/award/')
        selected,stats=prioritize_candidates(rows,{a:2},scope)
        self.assertEqual([r['source_url'] for r in selected],[b]);self.assertEqual(stats['already_tracked'],1)
        self.assertEqual(prioritize_candidates(rows,{a:1,b:2},scope)[0][0]['source_url'],a)
    def test_independent_evidence_and_expiry(self):
        now=datetime(2026,12,10,tzinfo=timezone.utc);title='International Student Scholarship';base=f'<h1>{title}</h1><p>Open to Nigerian students</p>'
        assess_page=lambda text:assess((base+text).encode(),title,now)
        self.assertEqual(assess_page('<p>Application deadline: 2026-12-30</p>')['status'],'confirmed')
        self.assertEqual(assess_page('<p>Application deadline: 2026-12-01</p>')['status'],'expired')
        self.assertNotEqual(assess_page('<p>Applications closed</p>')['status'],'confirmed')
        self.assertNotEqual(assess_page('<p>Application deadline: 2026-12-30</p><p>Nigerian applicants are not eligible</p>')['status'],'confirmed')
    def test_shared_service_and_browser_routes(self):
        web=read('backend/accounts/student_opportunities_r137.py');views=read('backend/cwic/views.py');template=read('backend/accounts/templates/accounts/student_web_r133.html')
        for fn in ('opportunities','opportunity_detail','opportunity_track'):
            body=web.split('def '+fn+'(',1)[1].split('\n\n@student_route',1)[0]
            self.assertIn('denied=_gate(request)',body);self.assertIn('if denied is not None:return denied',body)
        for fn in ('opportunity_catalogue','opportunity_detail_data'):
            body=views.split('def '+fn+'(',1)[1];self.assertLess(body.index('opportunity_access(request)'),body.index('visible(now,user=request.user)'))
        self.assertIn('private, no-store',views);self.assertIn('@csrf_protect',web);self.assertIn('_marker_valid(request)',web)
        for route in ('app/opportunities/','app/opportunities/<int:pk>/','app/opportunities/<int:pk>/track/'):
            self.assertIn(route,read('backend/config/urls.py'))
        locked=template.split("screen == 'opportunity_locked'",1)[1].split('{% elif',1)[0]
        for value in ('results','category','count','source_url','deadline','item.'):
            self.assertNotIn(value,locked)
    def test_recovery_and_worker_fences(self):
        discovery=read('backend/cwic/discovery_service053.py');verification=read('backend/cwic/opportunity_service054.py');visibility=read('backend/cwic/career_visibility056.py');importer=read('backend/cwic/management/commands/cwic_opportunity_import.py')
        for s in (discovery,verification):
            self.assertIn('except WorkerStop:',s);self.assertIn('owner_blocked_r137',s);self.assertIn('same_source(',s)
        self.assertIn('checked_at__lte=now',visibility);self.assertIn('permission_expires__gt=now',visibility);self.assertIn('verified_permission_digest=F',visibility)
        self.assertIn('owner_blocked_r137=False',visibility);self.assertIn('deadline__gt=now',visibility)
        self.assertIn('editorial_data(item,now)',discovery);self.assertIn('if limit==1:',verification)
        self.assertIn('OpportunitySource.objects.get_or_create',importer);self.assertNotIn('retrieve(',importer)
        self.assertNotIn('published=True',discovery)
    def test_no_model_or_external_fetch(self):
        s=read('backend/cwic/career_assistant_r137.py')
        for bad in ('/api/generate','retrieve(','requests.get','fetch_page(','discover(','catalogue_counts(','objects.create','objects.update'):
            self.assertNotIn(bad,s)
        self.assertIn('catalogue(SimpleNamespace',s);self.assertIn('eligible_jobs(state,include_experience=',read('backend/campus_gigs/views.py'));self.assertIn('visible(now,user=user)',s)
        self.assertIn('MAX_RESULTS=10',s)

if __name__=='__main__':unittest.main()
