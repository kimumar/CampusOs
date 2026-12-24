"""Portable evidence and source-resolution regressions. ORM/provider tests are separate."""
import json,sys,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from cwic.opportunity_policy_rules_r82 import exact_page_license,direct_manifest,page_policy,policy_key
from cwic.autonomous_source_rules056 import in_scope
from campus_gigs.beginner_rules_r82 import requirements_without_experience,visible_vacancy_text
from campus_gigs.semantics047 import assess
from campus_gigs.expansion043 import enrich_verified_page,enrich_from_page
NOW=datetime(2026,12,9,tzinfo=timezone.utc)
URL='https://example.org/awards/one'
LICENSE='https://creativecommons.org/licenses/by/4.0/'
ROW={'title':'Support specialist','application_url':'https://example.org/jobs/1','_screening_description':''}
TEXT='About the role\nWe provide support to customers and respond to requests throughout the working day.\nRequirements\nGood communication skills\nBasic computer literacy\nAbility to work in a team\nBenefits\nHealth coverage.'
HTML=('<main><h1>Support specialist</h1>'+''.join('<p>'+x+'</p>' for x in TEXT.splitlines())+'</main>').encode()
def manifest(**kw):
    d={'schema':1,'publisher':'Example University','automated_retrieval':True,'listing_redistribution':True,'grants':[{'domain':'opportunities','publisher':'Example University','host':'example.org','path_prefix':'/awards/','permission_url':'https://example.org/.well-known/campuswalk-career.json','basis':'Publisher explicitly permits automated retrieval and listing redistribution.','expires_at':(NOW+timedelta(days=30)).isoformat(),'seeds':[{'url':'https://example.org/awards/','format':'hub'}]}]};d.update(kw);return json.dumps(d).encode()
class R82(unittest.TestCase):
 def test_document_license(self):
    raw=f'<html><head><link rel="license" href="{LICENSE}"></head><body>Scholarship applications open</body></html>'.encode()
    self.assertEqual(exact_page_license(raw),LICENSE)
    self.assertIsNone(exact_page_license(raw.replace(b'Scholarship applications open',b'Commercial use is prohibited')))
    self.assertIsNone(exact_page_license(raw.replace(b'/by/',b'/by-nc/')))
    self.assertIsNone(exact_page_license(f'<footer><link rel="license" href="{LICENSE}"></footer>'.encode()))
 def test_exact_scope(self):
    p=page_policy(URL,LICENSE,NOW+timedelta(days=3));self.assertTrue(in_scope(URL,p));self.assertFalse(in_scope(URL+'/child',p));self.assertFalse(in_scope('https://example.org/awards/two',p));self.assertFalse(in_scope(URL+'?id=2',p));self.assertNotEqual(policy_key(URL,'page'),policy_key(URL,'manifest'))
 def test_manifest(self):
    self.assertEqual(len(direct_manifest(manifest(),'example.org',NOW)),1)
    for bad in [manifest(automated_retrieval=False),manifest(listing_redistribution=False),manifest(publisher='Wrong Publisher'),b'{"schema":1,"schema":2}']:
        with self.assertRaises(ValueError):direct_manifest(bad,'example.org',NOW)
    with self.assertRaises(ValueError):direct_manifest(manifest(),'other.org',NOW)
    self.assertEqual(direct_manifest(manifest(),'example.org',NOW+timedelta(days=31)),[])
 def test_explicit_signals(self):
    for x in ['Experience: none','Experience: 0','Professional experience is optional','Work experience preferred but not mandatory','Career changers are encouraged to apply','Undergraduates are invited to apply','Prior experience is not essential']:
        self.assertEqual(assess(ROW,x)['beginner'],'supported',x)
 def test_skills_only(self):
    self.assertTrue(requirements_without_experience(TEXT));self.assertEqual(assess(ROW,TEXT)['beginner'],'experience_not_stated')
    for x in [TEXT+'\nRequirements\nProfessional experience required',TEXT+'\nWe require proven professional experience.', 'Good communication skills',TEXT.replace('Basic computer literacy','Professional experience'),TEXT.replace('Basic computer literacy','Advanced level expertise')]:
        self.assertNotEqual(assess(ROW,x)['beginner'],'experience_not_stated',x)
    self.assertEqual(assess(dict(ROW,title='Senior support specialist'),TEXT)['beginner'],'excluded')
    self.assertEqual(assess(ROW,TEXT+'\nMinimum five years of experience required.')['beginner'],'excluded')
    self.assertEqual(assess(ROW,'Training provided to successful applicants.')['beginner'],'unresolved')
 def test_exact_page(self):
    self.assertIsNotNone(visible_vacancy_text(HTML,ROW['title']))
    self.assertIsNone(visible_vacancy_text(HTML,'Another role'))
    self.assertIsNone(visible_vacancy_text(HTML.replace(b'</main>',b'<h1>Other vacancy</h1></main>'),ROW['title']))
    self.assertIsNone(visible_vacancy_text(HTML.replace(b'</main>',b'<h2>Related jobs</h2></main>'),ROW['title']))
    r=enrich_verified_page(ROW,[],HTML);self.assertEqual(assess(r,r['_screening_description'])['beginner'],'experience_not_stated')
    self.assertIsNone(enrich_verified_page(ROW,[{'title':ROW['title'],'url':'https://other.org/1'}],HTML))
 def test_structured(self):
    for evidence,expected in [('Prior experience is optional','supported'),('Minimum five years of experience required','excluded')]:
        r=enrich_from_page(ROW,[{'title':ROW['title'],'experienceRequirements':evidence}]);self.assertEqual(assess(r,r['_screening_description'])['beginner'],expected)
    r=enrich_from_page(ROW,[{'title':ROW['title'],'employmentType':'INTERN'}]);self.assertEqual(assess(r,r['_screening_description'])['beginner'],'supported')
    r=enrich_verified_page(dict(ROW,_screening_description='Five years of experience required.'),[],HTML);self.assertEqual(assess(r,r['_screening_description'])['beginner'],'excluded')
 def test_wiring(self):
    read=lambda p:(ROOT/'backend'/p).read_text()
    for name in ('autonomous_opportunities056','career_search_m04','eu_funding_discovery_m04'):
        text=read('cwic/'+name+'.py');self.assertNotIn('qualification_due=None',text);self.assertNotIn("'qualification_due':None",text)
    q=read('cwic/autonomous_opportunities056.py');self.assertIn('resolve(s,timezone.now())',q);self.assertIn('probe_limit',q);self.assertIn('owner_blocked=False',q)
    self.assertIn('waiting.update(qualification_due=now',read('cwic/career_search_m04.py'))
    self.assertIn('assert_current_document(raw,policy)',read('cwic/opportunity_service054.py'))
    self.assertIn('auto_excluded_sources',read('cwic/management/commands/cwic_opportunity_status056.py'))
    self.assertIn('experience_not_stated',read('campus_gigs/engine036.py'))
if __name__=='__main__':unittest.main()
