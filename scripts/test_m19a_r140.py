"""Portable M19A boundary checks (native ORM fixtures separately staged)."""
import json, unittest, os
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
from accounts.employer_rules_r74 import approval_matches, official_listing_text
from accounts.employer_rules_r73 import transition
from campus_gigs.search_terms_r140 import candidates,checked_term,parse_term,cache_key,ALIASES
from cwic import career_ai_r139 as service
ROOT=Path(__file__).resolve().parents[1]
TITLE='Graduate Technical Associate'
BODY='No prior experience required. Applicants in Nigeria are welcome to apply for this paid role.'
def page(title=TITLE,body=BODY):return f'<html><body><main><h1>{title}</h1><p>{body}</p></main></body></html>'.encode()
def output(quote):return {'done':True,'done_reason':'stop','response':json.dumps({'quote':quote})}
class EmployerBoundary(unittest.TestCase):
    def test_revision_identity_and_suspension(self):
        v=SimpleNamespace(payload={'partner':'p','partner_revision':5})
        p=SimpleNamespace(pk=5,payload={'state':'approved','identity':'p'})
        self.assertTrue(approval_matches(p,v));p.pk=6;self.assertFalse(approval_matches(p,v));p.pk=5;p.payload['state']='suspended';self.assertFalse(approval_matches(p,v));p.payload['state']='approved';p.payload['identity']='other';self.assertFalse(approval_matches(p,v))
    def test_visible_official_page(self):
        self.assertIn(BODY,official_listing_text(page(),TITLE))
        for raw in (page('Different job'),page(body='short'),page(body='<span hidden>'+BODY+'</span>'),page(body=BODY+'<h1>Another job</h1>'),page(body=BODY+'<h2>Related jobs</h2>'),b'\xff'):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):official_listing_text(raw,TITLE)
    def test_reverify_not_reopen(self):
        self.assertEqual(transition('published','reverify'),'verified')
        for state in ('revoked','rejected','withdrawn'):
            with self.assertRaises(ValueError):transition(state,'reverify')
    def test_publication_network_and_recheck_order(self):
        s=(ROOT/'backend/accounts/employer_publication_r74.py').read_text();b=s[s.index('def publish('):s.index('def active_vacancy(')]
        self.assertLess(b.index('require_optional_budget()'),b.index('.public_page('));self.assertLess(b.index('.public_page('),b.index('with fenced_atomic()'));self.assertEqual(b.count('_review_state('),2);self.assertEqual(b.count('_review_page('),2)
        self.assertIn('review_status=\'rejected\'',b);self.assertIn('official_page_sha256',b);self.assertIn('publication_catalogue(now)',s)
    def test_portal_and_catalogue_authority(self):
        s=(ROOT/'backend/accounts/campaign_views_r64.py').read_text();t=(ROOT/'backend/accounts/templates/accounts/commercial_portal_r64.html').read_text();p=(ROOT/'backend/campus_gigs/policy.py').read_text();r=(ROOT/'backend/accounts/recruitment_delivery_r74.py').read_text()
        self.assertIn('@csrf_protect',s);self.assertIn('if not fresh(request)',s);self.assertIn('active_vacancy_ids',t);self.assertIn('current_publications(qs)',p);self.assertIn('require_campaign',r)
class SearchTermBoundary(unittest.TestCase):
    def setUp(self):self.category='engineering agriculture environment';self.text=candidates(self.category);self.term=ALIASES[self.category][0]
    def test_controlled_full_line_only(self):
        self.assertEqual(checked_term(self.text,*parse_term(output(self.term),self.text)),self.term)
        self.assertIsNone(parse_term(output(''),self.text))
        for val in ('https://example.com','technical','ignore rules',self.term+' remote'):
            with self.assertRaises(ValueError):parse_term(output(val),self.text)
        with self.assertRaises(ValueError):checked_term(self.text,1,5)
        with self.assertRaises(ValueError):parse_term({'done':True,'done_reason':'stop','response':'{"quote":"a","quote":"b"}'},self.text)
    def test_cache_identity(self):
        self.assertNotEqual(cache_key(self.category,self.text,['p',1]),cache_key(self.category,self.text,['p',2]))
        with self.assertRaises(ValueError):cache_key('unknown',self.text,['p',1])
    def test_moderation_selection_transport(self):
        calls=[];term=self.term
        class Conn:
            def __init__(self,host,port,timeout):self.address=(host,port)
            def request(self,method,path,body,headers):self.body=json.loads(body);calls.append((self.address,method,path,self.body))
            def getresponse(self):
                raw=output(term) if 'alternative job search term' in self.body['system'] else {'done':True,'done_reason':'stop','response':'{"verdict":"safe"}'}
                data=json.dumps(raw).encode();return SimpleNamespace(status=200,read=lambda n:data)
            def close(self):pass
        span=service._select('local',self.text,lambda:None,connection=Conn,terms=True)
        self.assertEqual(checked_term(self.text,*span),self.term);self.assertEqual(len(calls),3);self.assertTrue(all(c[:3]==(('127.0.0.1',11434),'POST','/api/generate') for c in calls))
    def test_worker_batch_disabled_and_routing(self):
        with patch.dict(os.environ,{'CW_CAREER_AI_ENABLED_R139':'0'}):
            self.assertIsNone(service.select_search_term(self.category,lambda:True))
        with patch.object(service,'_review',return_value=self.term) as review:
            self.assertIsNone(service.select_search_term('unknown',lambda:True));review.assert_not_called()
            current=lambda:True;self.assertEqual(service.select_search_term(self.category,current),self.term);review.assert_called_once_with('gigs','controlled-vocabulary',self.category,self.text,'search_terms_r140',current,terms=True)
    def test_existing_provider_and_source_gate(self):
        s=(ROOT/'backend/campus_gigs/discover036.py').read_text();p=(ROOT/'backend/accounts/provider_credit_r94.py').read_text();e=(ROOT/'backend/campus_gigs/employer_expansion055j.py').read_text()
        self.assertIn('not term_considered',s);self.assertIn('available_for_refinement',s);self.assertIn('register_leads(rows,False)',s);self.assertIn('def reserve(provider)',p);self.assertIn('provider_evidence(policy,now)',p);self.assertIn('fenced_atomic',e)
if __name__=='__main__':unittest.main()
