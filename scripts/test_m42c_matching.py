"""Portable M42C ranking, evidence and typed parity tests. No ORM/device claims."""
import unittest, ast, sys
from pathlib import Path
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from campus_gigs.department_matching import matching_context, advisory_match, ranked_candidates, MAX_MATCH_CANDIDATES
from cwic.eligibility_rules055 import reviewed_match
from cwic.career_rules056 import recommendation_order
from cwic.chat_router_r161 import route
from cwic.chat_service_r161 import display
ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,13,tzinfo=timezone.utc)
def row(i, **kw):
    return dict(id=i,title='Student internship',arrangement='remote',nigeria_eligibility_status='confirmed',payment_status='paid',experience_status='supported',category_slugs=['software'],last_verified=NOW.isoformat(),student_work_evidence={'role_types':['internship','part_time'],'weekly_hours':[8,12],'hours_status':'supported','flexibility':'flexible','qualification_signals':['degree','enrolled_student'],'conflicts':[]},skill_evidence=[{'skill':'Python','level':'required'},{'skill':'SQL','level':'required'}],**{})|kw
class Matching(unittest.TestCase):
    def test_explicit_context(self):
        c=matching_context('remote SIWES; skills: Python, SQL; hours: 15');self.assertEqual(c['mode'],'remote');self.assertEqual(c['roles'],['internship']);self.assertEqual(c['skills'],{'Python','SQL'});self.assertEqual(c['hours'],15);self.assertEqual(c['text'],'')
        self.assertTrue(matching_context('paid remote work')['paid']);self.assertEqual(matching_context('Data analysis')['text'],'data analysis')
        for bad in ('x'*121,'work; hours: 0','work; hours: 85','work; hours: 3.5','work; hours: 10; hours: 12','work; skills: made up','work; account: victim','work\n'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):matching_context(bad)
    def test_confirmed_over_uncertain_and_stable_ties(self):
        rows=[row(1,nigeria_eligibility_status='unknown'),row(2,nigeria_eligibility_status='potential'),row(3),row(4),row(5,nigeria_eligibility_status='excluded')]
        c=matching_context('remote internship');r=ranked_candidates(rows,c);self.assertEqual([x['id'] for x in r],[4,3,2,1]);self.assertEqual(r[-1]['nigeria_eligibility_status'],'unknown');self.assertTrue(any('not confirmed' in x for x in r[-1]['match_checks']))
        self.assertEqual([x['id'] for x in ranked_candidates(list(reversed(rows)),c)],[4,3,2,1])
    def test_hours_skill_and_qualification(self):
        c=matching_context('remote internship; skills: Python; hours: 12');a=advisory_match(row(1),c,department='Computer Science',verified_enrollment=True)
        self.assertEqual(a['matched_skills'],['Python']);self.assertEqual(a['unconfirmed_required_skills'],['SQL']);self.assertTrue(any('fit' in x for x in a['recommendation_reasons']));self.assertTrue(any('degree' in x for x in a['match_checks']));self.assertTrue(any('membership recorded' in x for x in a['recommendation_reasons']))
        b=row(2,student_work_evidence={'role_types':['internship'],'weekly_hours':[30,40],'hours_status':'supported'})
        r=ranked_candidates([b,row(1)],c);self.assertEqual(r[0]['id'],1);self.assertTrue(any('exceed' in x for x in r[1]['match_checks']))
        unknown=advisory_match(row(1,student_work_evidence={},skill_evidence=[]),c);self.assertFalse(unknown['matched_skills']);self.assertTrue(any('hours not confirmed' in x for x in unknown['match_checks']))
    def test_missing_profile_and_conflicts(self):
        c=matching_context('remote flexible work');a=advisory_match(row(1,student_work_evidence={'weekly_hours':[5,10],'hours_status':'conflict','flexibility':'conflict','conflicts':['weekly_hours_conflict','flexibility_conflict']}),c)
        self.assertFalse(any('Flexible hours explicitly' in x for x in a['recommendation_reasons']));self.assertEqual(a['unconfirmed_required_skills'],[]);self.assertTrue(any('Conflicting' in x for x in a['match_checks']))
        self.assertFalse(any('department' in x for x in a['recommendation_reasons']));self.assertEqual(ranked_candidates([],c),[])
    def test_bounds_and_location(self):
        c=matching_context('remote work');rows=[row(i) for i in range(1,MAX_MATCH_CANDIDATES+3)];self.assertEqual(len(ranked_candidates(rows,c)),MAX_MATCH_CANDIDATES);self.assertNotIn(MAX_MATCH_CANDIDATES+1,[x['id'] for x in ranked_candidates(rows,c)])
        self.assertEqual(ranked_candidates([row(1,arrangement='onsite')],c),[])
    def test_course_interest_and_freshness(self):
        c=matching_context('work');general=row(1,category_slugs=['general']);course=row(2);older=row(3,last_verified=(NOW-timedelta(days=1)).isoformat());self.assertEqual([x['id'] for x in ranked_candidates([general,course,older],c,department='Computer Science')],[2,3,1])
    def test_reviewed_opportunity_status_parity(self):
        o=SimpleNamespace(verified_at=NOW,source_url='https://example.test/award');m=SimpleNamespace(unit=SimpleNamespace(department_id=1),level='300')
        c=SimpleNamespace(verified_at=NOW,departments=SimpleNamespace(all=lambda:[SimpleNamespace(pk=1)]),levels=['300'],minimum_cgpa=None,cgpa_scale=None,evidence_excerpt='Review department and level')
        self.assertEqual(reviewed_match(o,c,m)['status'],'academic_match');self.assertEqual(reviewed_match(o,c,None)['status'],'profile_unverified');self.assertEqual(reviewed_match(o,c,SimpleNamespace(unit=SimpleNamespace(department_id=2),level='300'))['status'],'criteria_mismatch');c.verified_at=NOW-timedelta(days=1);self.assertEqual(reviewed_match(o,c,m)['status'],'criteria_incomplete')
        self.assertLess(recommendation_order('academic_match',None,2),recommendation_order('criteria_incomplete',NOW,1));self.assertLess(recommendation_order('cgpa_review_required',None,2),recommendation_order('profile_unverified',NOW,1))
    def test_router_and_exact_source_projection(self):
        for q in ['Find remote flexible entry-level work','Find SIWES placements','Find remote internship; skills: Python; hours: 10','recommend jobs for me']:
            r=route(q,plus=True);self.assertEqual(r['tool'],'career.gigs.read');matching_context(r['args']['query'])
        self.assertEqual(route('recommend opportunities for me',plus=True)['tool'],'career.opportunities.match')
        source='https://example.test/job/123?x=4';data={'kind':'career_results','results':[row(1,application_url=source,source='Official publisher',recommendation_reasons=['Advisory match'],match_checks=['Confirm requirements'])]}
        answer=display(data);self.assertIn(source,answer);self.assertIn('Official publisher',answer);self.assertIn('Confirm requirements',answer);self.assertIn('confirmed',answer)
        self.assertIn('No matching verified listings',display({'kind':'career_results','results':[]}))
    def test_authority_and_consumer_wiring(self):
        def src(p):return (ROOT/p).read_text()
        v=src('backend/campus_gigs/views.py');a=src('backend/cwic/career_assistant_r137.py');p=src('backend/campus_gigs/policy.py');o=src('backend/cwic/ecosystem055n.py');d=src('backend/cwic/completion055.py')
        self.assertIn('ordered[:MAX_MATCH_CANDIDATES]',v);self.assertIn('assistant_limit=MAX_RESULTS',a);self.assertIn('eligible_jobs(state,include_experience=',v);self.assertIn('matches_selection(qs,user)',p);self.assertIn('reviewed_match(o,c,m)',o);self.assertIn('reviewed_match(item,criteria,member(request.user))',d)
        self.assertIn('premium_eligible(request.user)',v);self.assertIn('fresh_user(user,\'opportunities\')',o);self.assertIn('private, no-store',v);self.assertIn('generated\':False',a)
        self.assertNotIn('recover(',a);self.assertNotIn('fetch_page(',a)
        ui=src('backend/accounts/templates/accounts/student_web_r133.html');self.assertIn('job.match_checks',ui);self.assertIn('cw-local-career-skills',ui);self.assertIn('vacancySkills046d',src('mobile/lib/screens/campus_gigs_screen.dart'))
