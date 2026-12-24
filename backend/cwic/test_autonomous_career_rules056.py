import unittest,json
from datetime import datetime,timezone,timedelta
from .autonomous_source_rules056 import grants,in_scope,score
from .opportunity_rules054 import assess
from .career_rules056 import directory_leads,funding
from .discovery053 import category,parse_feed
from campus_gigs.semantics047 import assess as job_assess
from .opportunity_semantics056 import fee_text

class AutonomousCareerRules056(unittest.TestCase):
    now=datetime(2026,12,4,tzinfo=timezone.utc)
    def grant(self,**kw):
        row=dict(domain='opportunities',publisher='Synthetic University',host='example.test',path_prefix='/awards/',permission_url='https://example.test/terms',basis='Synthetic explicit permission fixture; no real source.',expires_at='2027-03-01T00:00:00Z',seeds=[{'url':'https://example.test/awards/index','format':'hub'}]);row.update(kw);return row
    def test_grant_scope_and_expiry(self):
        p=grants(json.dumps([self.grant()]),self.now)[0]
        for url in ['https://example.test/awards/a','https://example.test/awards/a?id=2']:self.assertTrue(in_scope(url,p))
        for url in ['https://evil.test/awards/a','https://example.test/private/a','https://example.test/awards/../private','https://example.test/awards/%2e%2e/private','https://example.test/awards/a?token=secret','https://example.test/awards-b/a','http://example.test/awards/a']:self.assertFalse(in_scope(url,p))
        self.assertEqual(grants(json.dumps([self.grant(expires_at='2026-01-01T00:00:00Z')]),self.now),[])
        with self.assertRaises(ValueError):grants(json.dumps([self.grant(domain='recruitment')]),self.now)
    def test_permission_gates(self):
        args=dict(permission=True,authentic=True,robots=True,quality=True,relevance=True,reliable=True,fresh=False)
        self.assertEqual(score(**args),(90,True))
        for key in ('permission','authentic','robots','quality','relevance','reliable'):
            self.assertFalse(score(**(args|{key:False}))[1])
    def page(self,eligibility='Applications are invited from African students',deadline='Apply by 15th February 2027',extra=''):
        title='International Research Fellowship';raw=f'<h1>{title}</h1><p>{eligibility}</p><p>{deadline}</p><p>Early-career researchers</p>{extra}'.encode();return assess(raw,title,self.now)
    def test_natural_dates_and_eligibility(self):
        r=self.page();self.assertEqual(r['status'],'confirmed');self.assertEqual(r['deadline'],datetime(2027,2,14,10,tzinfo=timezone.utc));self.assertIn('conservative',r['deadline_excerpt'])
        for date in ['Closing date: February 15, 2027','Applications close on 2027-02-15','Application deadline: 2027-02-15T12:00:00Z']:
            self.assertEqual(self.page(deadline=date)['status'],'confirmed',date)
        for date in ['Apply by 03/04/2027','Apply by February 15','Apply by 31 February 2027','Apply by 15 February 2027 at 9am']:
            self.assertNotEqual(self.page(deadline=date)['status'],'confirmed',date)
        self.assertNotEqual(self.page(extra='<p>Closing date: February 16, 2027</p>')['status'],'confirmed')
    def test_conflicts_and_fees(self):
        for text in ['Open to African students except Nigerians','Not open to African students','International students eligible','Open to all nationalities; applicants must be residents of Canada']:
            self.assertNotEqual(self.page(eligibility=text)['status'],'confirmed',text)
        for extra in ['<p>Applications closed</p>','<p>Application fee required</p>','<p>Applicants must be resident in Canada</p>']:
            self.assertNotEqual(self.page(extra=extra)['status'],'confirmed',extra)
        self.assertEqual(self.page(extra='<p>No application fee required.</p>')['status'],'confirmed')
        self.assertIn('application fee required',fee_text('No application fee required for one programme; application fee required for this award.'))
    def test_rolling_intake(self):
        r=self.page(deadline='Applications are accepted on a rolling basis');self.assertEqual(r['status'],'confirmed');self.assertIsNone(r['deadline']);self.assertIn('rolling',r['deadline_excerpt'])
        self.assertNotEqual(self.page(deadline='Deadline: rolling')['status'],'confirmed')
    def test_discovery_semantics(self):
        self.assertEqual(category('University bursary 2027'),'scholarship');self.assertEqual(category('Academic mobility for students'),'exchange');self.assertEqual(category('Student leadership programme'),'academic_development')
        expanded = {
            'Undergraduate Research Assistantship 2027': 'research',
            'Student Travel Grant 2027': 'grant',
            'Student Research Conference 2027': 'conference',
            'Student Pitch Contest 2027': 'competition',
            'Student Startup Seed Funding 2027': 'entrepreneurship',
            'Student Leadership Summit 2027': 'academic_development',
            'Professional Certification Programme 2027': 'certification',
        }
        for title, expected in expanded.items(): self.assertEqual(category(title), expected, title)
        from .opportunity_semantics056 import eligibility
        self.assertTrue(eligibility(['Applications are invited from residents of Nigeria', 'Currently enrolled undergraduate students']))
        self.assertFalse(eligibility(['Applications are invited from African students except Nigerians']))
        resident_student = '<h1>Student Venture Fellowship</h1><p>Applications are invited from residents of Nigeria</p><p>Apply by 15 February 2027</p><p>Currently enrolled undergraduate students</p><p>Tuition fee waiver provided</p>'.encode()
        self.assertEqual(assess(resident_student, 'Student Venture Fellowship', self.now)['status'], 'confirmed')
        self.assertEqual(funding(['A tuition fee waiver is provided'])[0], 'partially_funded')
        p=grants(json.dumps([self.grant()]),self.now)[0]
        raw=b'<a href="/awards/funding">Funding opportunities</a><a href="https://evil.test/awards/other">Scholarships</a><link rel="alternate" type="application/rss+xml" href="/awards/feed">'
        self.assertEqual(set(directory_leads(raw,'https://example.test/awards/index',lambda u:in_scope(u,p))),{('https://example.test/awards/funding','hub'),('https://example.test/awards/feed','feed')})
        self.assertEqual(funding(['Covers all tuition fees and living expenses'])[0],'fully_funded')
    def test_job_semantics(self):
        r=job_assess({'title':'Analyst','location':'Remote'},'Portfolio projects accepted as relevant experience. This role is completely remote. We welcome candidates from any country.')
        self.assertEqual(r['beginner'],'supported');self.assertTrue(r['remote_signal']);self.assertTrue(r['global_signal'])
        self.assertEqual(job_assess({'title':'Senior Analyst'},'No industry experience needed')['beginner'],'excluded')
