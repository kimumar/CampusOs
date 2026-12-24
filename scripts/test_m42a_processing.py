"""M42A portable evidence tests; no database or network acceptance claims."""
import unittest,ast
from pathlib import Path
from datetime import datetime,timezone,timedelta
from campus_gigs.semantics047 import assess,student_work_facts
from campus_gigs.qualification044 import pay
from campus_gigs.safety036 import pay_evidence,checked
from campus_gigs.auto_rules import explicitly_excludes_nigeria,worldwide_hiring_evidence
from campus_gigs.queue047 import dimensions,prioritize_rows
from campus_gigs.backlog_cursor_r101 import next_cursor,cursor_value
from campus_gigs.backlog_rules_r81 import unchanged_retry_due
from campus_gigs.duplicate_rules055l import canonical_application
from cwic.opportunity_rules054 import assess as opportunity
from cwic.career_pipeline_m04 import prioritize_candidates
from cwic.opportunity_semantics056 import eligibility,deadlines
ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,13,tzinfo=timezone.utc)
BASE={'title':'Part-time Support Internship','source_id':'a','location':'Remote - Nigeria','workplace_type':'remote'}
def source(p):return (ROOT/p).read_text()
class Processing(unittest.TestCase):
    def test_student_roles_and_hours(self):
        for title,expected in [('Paid SIWES Internship','internship'),('Freelance Writer','freelance'),('Part-time Assistant','part_time'),('Entry-level Analyst','entry_level'),('Short-term Contract','short_contract')]:
            with self.subTest(title=title): self.assertIn(expected,student_work_facts({'title':title},'')['role_types'])
        facts=student_work_facts(BASE,'20 hours per week. Flexible working hours. Bachelor’s degree required.')
        self.assertEqual(facts['weekly_hours'],[20,20]);self.assertEqual(facts['flexibility'],'flexible');self.assertIn('degree',facts['qualification_signals'])
    def test_conflicting_and_unknown_hours(self):
        f=student_work_facts(BASE,'10 to 20 hours per week. 40 hours per week. Fixed schedule. Flexible schedule.')
        self.assertEqual(f['hours_status'],'conflict');self.assertIsNone(f['weekly_hours']);self.assertEqual(f['flexibility'],'conflict')
        for text in ('Hours may be 10 hours per week.','Training is available 10 hours per week.','We offer benefits.'):
            self.assertEqual(student_work_facts(BASE,text)['hours_status'],'unknown')
    def test_beginner_not_inferred(self):
        self.assertEqual(assess(BASE,'No experience required.')['beginner'],'supported')
        self.assertEqual(assess(BASE,'No experience required. Minimum four years of experience required.')['beginner'],'excluded')
        self.assertEqual(assess({'title':'Senior Engineer'},'No experience required.')['beginner'],'excluded')
        self.assertEqual(assess({'title':'Support Specialist'},'Work with our team.')['beginner'],'unresolved')
    def test_pay_conflicts_and_ambiguity(self):
        for title,desc,expect in [('Paid internship','No experience required.','paid'),('Internship','No prior paid work experience required.','unconfirmed'),('Internship','Expected salary $1000.','unconfirmed'),('Internship','Salary range not disclosed.','unconfirmed'),('Internship','Stipend may be offered.','unconfirmed'),('Internship','Unpaid role.','unpaid'),('Paid internship','Unpaid role.','conflict'),('Internship','Monthly stipend. No salary details provided.','paid')]:
            with self.subTest(title=title,desc=desc):self.assertEqual(pay(title,desc,pay_evidence)[0],expect)
    def test_nigeria_negative_overrides_global(self):
        for restriction in ('Nigerian applicants are not eligible.','Applicants from Nigeria cannot apply.','Not accepting applications from Nigeria.','Except Nigeria.','UK only.'):
            self.assertTrue(explicitly_excludes_nigeria('Candidates worldwide welcome. '+restriction))
        self.assertFalse(explicitly_excludes_nigeria('Applicants from Nigeria are welcome.'))
    def test_negated_worldwide_scope(self):
        for desc in ('We do not accept applicants worldwide.','Applicants worldwide may be considered.','Open to all countries except those with restrictions.'):
            self.assertFalse(worldwide_hiring_evidence(desc))
        self.assertTrue(worldwide_hiring_evidence('We accept applicants worldwide.'))
    def test_bounded_priority_and_evidence(self):
        rows=[{'source_id':'ordinary','title':'Support Specialist'}, {'source_id':'other','title':'Support Specialist'},BASE]
        out=prioritize_rows(rows,{'other':'evidence_sufficient','a':'evidence_sufficient'},4)
        self.assertEqual([x['source_id'] for x in out],['a','ordinary','other']);self.assertTrue(out[0]['_priority_recovery047'])
        d=dimensions(dict(BASE,_screening_description='20 hours per week. No experience required.'),'publish','evidence_sufficient',{'paid_confirmed':False,'arrangement':'remote'},'potential')
        self.assertEqual(d['student_work_r242']['weekly_hours'],[20,20]);self.assertEqual(d['dimensions']['geography'],'potential');self.assertEqual(d['dimensions']['compensation'],'undisclosed_or_unresolved')
    def test_official_opportunities(self):
        t='Student Scholarship Programme';base=f'<h1>{t}</h1><p>Open to Nigerian students</p><p>Application deadline: 2027-02-01T12:00:00Z</p>'.encode()
        self.assertEqual(opportunity(base,t,NOW)['status'],'confirmed')
        for bad in [base+b'<h1>Other Scholarship</h1>',base+b'<h2>Related scholarships</h2>',base+b'<p>Applicants from Nigeria are not eligible</p>',base+b'<p>Application deadline: 2027-02-02T12:00:00Z</p>',base+b'<p>Application fee is required</p>',base+b'<p>Applications closed</p>']:
            self.assertNotEqual(opportunity(bad,t,NOW)['status'],'confirmed')
        self.assertEqual(opportunity(base,t,datetime(2027,2,1,12,tzinfo=timezone.utc))['status'],'expired')
    def test_resume_dedup_and_expiry(self):
        urls=[{'source_url':f'https://example.test/award/{i}'} for i in range(205)]
        allowed=lambda u:u.startswith('https://example.test/award/')
        known={};seen=[]
        for _ in range(3):
            selected,_=prioritize_candidates(urls,known,allowed);seen.extend(r['source_url'] for r in selected);known.update({r['source_url']:2 for r in selected})
        self.assertEqual(len(seen),len(set(seen)));self.assertEqual(len(seen),205)
        self.assertEqual(next_cursor([1,2,3],3),3);self.assertEqual(next_cursor([4,5],3),0);self.assertEqual(cursor_value(True),0)
        self.assertLessEqual(unchanged_retry_due(999,NOW)-NOW,timedelta(hours=72))
        self.assertEqual(canonical_application('https://example.test/a?id=1&utm_source=x'), 'https://example.test/a?id=1')
        for url in ('http://example.test/a','https://user@example.test/a','https://other.test/a'):
            with self.assertRaises(ValueError):checked(url,{'example.test'})
    def test_wiring_and_authority(self):
        engine=source('backend/campus_gigs/engine036.py');views=source('backend/campus_gigs/views.py');policy=source('backend/campus_gigs/policy.py');service=source('backend/cwic/opportunity_service054.py')
        self.assertIn("return 'hold','compensation_conflict'",engine);self.assertIn("assessment=dimensions(row,decision,reason,meta,status)",engine);self.assertIn("meta['deadline']<=timezone.now()",engine)
        self.assertIn('"nigeria_eligibility_status": job.nigeria_eligibility_status',views);self.assertNotIn('"confirmed" if job.nigeria_eligible',views)
        self.assertIn('Q(nigeria_eligibility_status="confirmed")',views);self.assertIn('"potential", "unknown"',views);self.assertIn('deadline__gt=now',policy)
        self.assertIn('source_current(current.source,a.opportunity.source_url)',service);self.assertIn("result['deadline']<=timezone.now()",service)
        self.assertIn('source__owner_blocked=False',service);self.assertIn('source__approved=True',service)
        self.assertIn('matches_selection(qs,user)',policy);self.assertIn("fresh_content_state(user,'gigs',paid=True)",policy)
        self.assertIn('JobCandidate.objects.get_or_create',source('backend/campus_gigs/ai_review_import034.py'))
        self.assertIn('review_status=\'published\'',source('backend/campus_gigs/legacy055k.py'))
    def test_no_model_in_new_projection(self):
        node=next(n for n in ast.parse(source('backend/campus_gigs/semantics047.py')).body if isinstance(n,ast.FunctionDef) and n.name=='student_work_facts')
        self.assertFalse(any(isinstance(n,(ast.Import,ast.ImportFrom)) for n in ast.walk(node)))
        self.assertIn('career_ai_enabled()',source('backend/cwic/opportunity_service054.py'))
        self.assertIn('generated\':False',source('backend/cwic/career_assistant_r137.py'))
