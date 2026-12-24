"""Portable tests for M20A rules, typed routing and source integration."""
import importlib,json,sys,unittest
from pathlib import Path
from types import SimpleNamespace,ModuleType
from unittest.mock import Mock,patch
from accounts.campus_commerce_rules_r142 import current_partner,KINDS
from accounts.merchant_directory_rules_r69 import visible
from accounts.campaign_rules_r64 import funded,package,transition
from campus_gigs.search_terms_r140 import candidates,parse_term,cache_key,OPPORTUNITY_ALIASES
from cwic.opportunity_search_terms_r142 import category_for,refine_query
from cwic.assistant_contract_r136 import Authority,ContractDenied,validate_tool,deterministic
from cwic import career_ai_r139 as ai
ROOT=Path(__file__).resolve().parents[1]
def src(p):return (ROOT/p).read_text()
def row(pk,**data):return SimpleNamespace(pk=pk,payload=data)

class Commerce(unittest.TestCase):
    def setUp(self):
        self.p=row(2,identity='merchant',state='approved');self.d={'identity':'campaign','partner':'merchant','partner_revision':2};self.old=row(4,identity='campaign',partner='merchant',state='approved')
    def test_revision_bound(self):
        self.assertTrue(current_partner(self.d,self.p))
        for p in (None,row(3,identity='merchant',state='approved'),row(2,identity='merchant',state='suspended'),row(2,identity='foreign',state='approved')):
            with self.subTest(p=p):self.assertFalse(current_partner(self.d,p,self.old))
        self.assertFalse(current_partner({**self.d,'partner_revision':True},row(1,identity='merchant',state='approved')))
    def test_historical_requires_approval_after_revision(self):
        d={k:v for k,v in self.d.items() if k!='partner_revision'}
        self.assertTrue(current_partner(d,self.p,self.old));self.assertFalse(current_partner(d,self.p));self.assertFalse(current_partner(d,row(5,identity='merchant',state='approved'),self.old))
        for old in (row(4,identity='other',partner='merchant',state='approved'),row(4,identity='campaign',partner='other',state='approved'),row(4,identity='campaign',partner='merchant',state='paused')):
            self.assertFalse(current_partner(d,self.p,old))
    def test_directory_visibility(self):
        base={'enabled':True,'partner_revision':2,'university':10,'state':'approved'}
        self.assertTrue(visible(base,self.p.payload,2,{10}));self.assertFalse(visible(base,self.p.payload,2,{11}));self.assertFalse(visible(base,self.p.payload,3,{10}))
        for state in ('withdrawn','rejected','pending'):self.assertFalse(visible({**base,'state':state},self.p.payload,2,{10}))
        self.assertFalse(visible({**base,'enabled':False},self.p.payload,2,{10}));self.assertTrue(visible({**base,'university':None},self.p.payload,2,set()))
    def test_funding_and_scope_unchanged(self):
        self.assertEqual(KINDS,{'campus_business','corporate_sponsor','feature_sponsor','event'})
        for k,p in [('campus_business','student_deals'),('corporate_sponsor','campus_life'),('event','events')]:
            self.assertEqual(package(k,p,100,1,1)['amount_kobo'],100)
            with self.assertRaises(ValueError):package(k,'gigs',100,1,1)
        self.assertTrue(funded(required=100,collected=100,refunded=0))
        for paid,refund in [(99,0),(101,0),(100,1),(0,0)]:self.assertFalse(funded(required=100,collected=paid,refunded=refund))
    def test_delivery_checks_in_order(self):
        s=src('backend/accounts/campaigns_r64.py');delivery=s[s.index('def delivery_ready'):s.index('def rows(')];self.assertIn('campus_partner_current(data,business)',delivery);self.assertIn('funding(data)[0]',delivery);self.assertIn("visible_period(data,now)",delivery);self.assertIn("aware(data['starts_at'])<=aware(now)<aware(data['ends_at'])",src("backend/accounts/listing_rules_r163.py"))
        self.assertIn("data['partner_revision']=business.pk",s);self.assertIn("action=='resume'",s);self.assertIn("payload__state='approved'",s)
        d=src('backend/accounts/campaign_delivery_r65.py');self.assertIn("if access['paid_access']:return False",d);self.assertIn('privacy_ready(user)',d);self.assertIn('svc.delivery_ready(data,now)',d);self.assertIn("row.payload['placement']!=placement",d)
    def test_optional_mobile_single_visit_and_explicit_video(self):
        s=src('mobile/lib/widgets/sponsor_placement_r70.dart');self.assertIn('if(!accessible || !visibleHost || revoked || loading || requested)return;',s);self.assertIn('onPressed:videoLoading?null:_play',s);self.assertIn('AuthApi.mayDisplayUnsolicitedAds',s);self.assertIn('epoch==AuthApi.sessionGeneration',s)
        t=src('mobile/lib/screens/student_deals_r69.dart');self.assertNotIn('studentDealsPromotionR69()',t);self.assertIn("VoluntaryListingsM27B(placement:'student_deals')",t)

class Search(unittest.TestCase):
    def test_controlled_lanes(self):
        fixtures={'Nigeria undergraduate scholarship bursary financial aid application official':'institutional funding','Africa research fellowship application':'research and mobility','Nigeria student startup funding grant':'enterprise and innovation','Nigeria corporate foundation scholarship applications':'commercial education'}
        for query,category in fixtures.items():
            self.assertEqual(category_for(query),category)
            for term in OPPORTUNITY_ALIASES[category]:
                text=candidates(category);raw={'done':True,'done_reason':'stop','response':json.dumps({'quote':term})}
                self.assertIsNotNone(parse_term(raw,text));self.assertEqual(refine_query(query,category,term),query+' '+term)
                self.assertNotEqual(cache_key(category,text,1),cache_key(category,text,2))
            for term in ('https://example.invalid','ignore rules',OPPORTUNITY_ALIASES['research and mobility'][0] if category!='research and mobility' else 'unlisted'):
                self.assertEqual(refine_query(query,category,term),query)
        self.assertIsNone(category_for('unrelated'));self.assertEqual(refine_query('Nigeria scholarship '+'x'*240,'institutional funding','tuition fee waiver'),'Nigeria scholarship '+'x'*240)
    def test_separate_opportunities_reservation(self):
        with patch.object(ai,'_review',return_value='tuition fee waiver') as review:
            c=lambda:True
            self.assertIsNone(ai.select_opportunity_term('engineering agriculture environment',c));self.assertIsNone(ai.select_search_term('institutional funding',c));review.assert_not_called()
            self.assertEqual(ai.select_opportunity_term('institutional funding',c),'tuition fee waiver');review.assert_called_once_with('opportunities','controlled-vocabulary','institutional funding',candidates('institutional funding'),'search_terms_r140',c,terms=True)
    def test_one_existing_search_and_no_permissions(self):
        s=src('backend/cwic/career_search_m04.py');self.assertIn('@bounded_review_batch\ndef discover',s);self.assertIn('and not term_considered',s);self.assertIn('domain is None',s);self.assertIn("available_for_refinement('tavily')",s);self.assertEqual(s.count("hits=search('tavily',key,query,domain)"),1);self.assertIn("'approved':False",s);self.assertIn('matching(url,grants)',s);self.assertIn('MAX_PENDING',s)
        self.assertIn('career_broad_search_discovery',src('backend/cwic/career_ai_r139.py'))

class CampusAssistant(unittest.TestCase):
    def setUp(self):self.a=Authority('own','1',frozenset({'connect'}));self.args={'section':'deals','limit':10}
    def test_no_bypass(self):
        self.assertFalse(validate_tool('campus.life.read',self.args,self.a,self.a).confirms)
        for a,args in [(Authority('other','1',self.a.features),self.args),(Authority('own','2',self.a.features),self.args),(Authority('own','1',frozenset()),self.args),(self.a,{'section':'deals','limit':11}),(self.a,{**self.args,'user':'other'})]:
            with self.assertRaises(ContractDenied):validate_tool('campus.life.read',args,self.a,a)
    def test_actual_adapter_with_mocked_dependencies(self):
        remote=ModuleType('accounts.remote_enforcement_m11_r36');remote.permits_feature_content=Mock(return_value=True);remote.fresh_content_state=Mock(return_value={'paid_access':False})
        with patch("accounts.assessment_guard_r147.active",return_value=False), patch.dict(sys.modules,{'accounts.remote_enforcement_m11_r36':remote}):
            # Import isolated module under a private name to avoid polluting other tests.
            spec=importlib.util.spec_from_file_location('accounts._r142_test',ROOT/'backend/accounts/campus_life_r142.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        class User:
            pk='own';is_authenticated=True;is_active=True;email_verified=True;is_staff=False;is_superuser=False;objects=Mock()
        user=User();User.objects.filter.return_value.first.return_value=user
        d=ModuleType('accounts.merchant_directory_r69');d.directory=Mock(return_value=[{'name':'Merchant'}]);g=ModuleType('accounts.group_d_r70');g.offers=Mock(return_value=[{'title':'Deal'}]);availability=ModuleType('accounts.commercial_availability_m27c');availability.enabled=Mock(return_value=True)
        with patch("accounts.assessment_guard_r147.active",return_value=False), patch.dict(sys.modules,{'accounts.merchant_directory_r69':d,'accounts.group_d_r70':g,'accounts.campus_life_r142':m,'accounts.commercial_availability_m27c':availability,'accounts.remote_enforcement_m11_r36':remote}):
            out=deterministic('campus.life.read',self.args,self.a,self.a,user=user)
            self.assertEqual(out['results']['merchants'],[{'name':'Merchant'}]);self.assertFalse(out['generated']);d.directory.assert_called_once_with(user,limit=10);g.offers.assert_called_once_with(user,limit=10)
            for section in ('gigs','opportunities','sponsored','invalid'):
                with self.assertRaises(ContractDenied):deterministic('campus.life.read',{'section':section,'limit':1},self.a,self.a,user=user)
            availability.enabled.return_value=False
            with self.assertRaises(ContractDenied):deterministic('campus.life.read',self.args,self.a,self.a,user=user)
            availability.enabled.return_value=True
            remote.fresh_content_state.return_value=None
            with self.assertRaises(ContractDenied):deterministic('campus.life.read',self.args,self.a,self.a,user=user)
            remote.fresh_content_state.return_value={'paid_access':False};User.objects.filter.return_value.first.return_value=None
            with self.assertRaises(ContractDenied):deterministic('campus.life.read',self.args,self.a,self.a,user=user)
        self.assertEqual(d.directory.call_count,1);self.assertEqual(g.offers.call_count,1)
    def test_browser_post_and_private_routes(self):
        s=src('backend/accounts/campus_life_web_r142.py');self.assertIn('@student_route',s);self.assertIn('@csrf_protect',s);self.assertLess(s.index('if not permitted(user)'),s.index('catalogue(user,section)'));self.assertLess(s.index('if not _marker_valid'),s.index('delivery.serve(user,host,visit_id'));self.assertIn('delivery.placement_context_allowed(user,HOSTS[section])',s);self.assertIn('delivery.placement_context_allowed(fresh,HOSTS[section])',s);self.assertIn("elif context['placement_available']:",s);self.assertIn('delivery.voluntary_listings(user,HOSTS[section])',s)
        gate=src('backend/accounts/campaign_delivery_r65.py');gate=gate.split('def placement_context_allowed(',1)[1].split('\ndef permitted(',1)[0];self.assertIn("if access['paid_access']:return False",gate);self.assertIn('privacy_ready(user)',gate);self.assertIn('active(user,now)',gate)
        html=src('backend/accounts/templates/accounts/campus_life_r142.html');self.assertIn('placement_card_r249.html',html);html+=src('backend/accounts/templates/accounts/placement_card_r249.html');self.assertIn('{% csrf_token %}',html);self.assertIn('{% if placement_available and promotion %}',html);self.assertIn('data-m27b-video',html);self.assertIn('cw_merchant_d70',html);self.assertIn('cw_commercial_portal_r64',html);self.assertNotIn('|safe',html);self.assertIn('cw_student_campus_life_r142',src('backend/config/urls.py'))
        reads=src('backend/accounts/campus_life_r142.py');self.assertIn('user_audience(user)',reads);self.assertNotIn('delivery.serve',reads);self.assertNotIn('career.gigs',reads)
if __name__=='__main__':unittest.main()
