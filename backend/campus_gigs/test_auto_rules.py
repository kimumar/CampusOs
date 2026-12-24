import unittest
from campus_gigs.department_matching import career_slugs
from campus_gigs.auto_rules import evaluate

class MatcherTests(unittest.TestCase):
    def test_temporary_screening_only(self):
        from campus_gigs.discovery.collector import normalise
        source={'provider':'greenhouse','employer':'Employer','name':'Board'}
        jobs=normalise(source,{'jobs':[{'id':1,'title':'Research Intern','location':{'name':'Remote Nigeria'},'content':'<p>Paid internship</p>','absolute_url':'https://example.com/apply'}]})
        self.assertEqual(jobs[0]['description'],'')
        self.assertEqual(jobs[0]['_screening_description'],'Paid internship')
    def test_economics(self): self.assertIn('economic-research',career_slugs('Economics'))
    def test_political_science(self): self.assertIn('policy-research',career_slugs('Political Science'))
    def test_english(self): self.assertIn('editing',career_slugs('English Language'))
    def test_physics(self): self.assertIn('laboratory',career_slugs('Physics'))
    def test_agriculture(self): self.assertIn('agribusiness',career_slugs('Agricultural Economics'))
    def test_unknown(self): self.assertEqual(career_slugs('New University Department XYZ'),{'general'})
    def test_negative_senior(self):
        decision,_,_=evaluate({'title':'Senior Economist','location':'Remote Nigeria','description':'Paid internship, monthly salary 100000','application_url':'https://example.com/job'},True)
        self.assertEqual(decision,'reject')
    def test_unpaid_visible_with_label(self):
        decision,reason,meta=evaluate({'title':'Research Intern','location':'Remote Nigeria','description':'Unpaid internship','application_url':'https://example.com/job'},True)
        self.assertEqual(decision,'eligible')
        self.assertEqual(meta['pay_status'],'unpaid')
    def test_unlicensed_never_publishes(self):
        decision,_,_=evaluate({'title':'Research Intern','location':'Remote Nigeria','description':'Paid internship, monthly salary ₦60000. Nigeria applicants accepted','application_url':'https://example.com/job'},False)
        self.assertEqual(decision,'hold')
    def test_strict_eligible(self):
        decision,_,_=evaluate({'title':'Market Research Intern','location':'Remote Nigeria','description':'Paid internship, monthly salary ₦60000. Nigeria applicants accepted','application_url':'https://example.com/job'},True)
        self.assertEqual(decision,'eligible')
    def test_unknown_pay_allowed_with_disclaimer(self):
        d,r,m=evaluate({'title':'Research Intern','location':'Remote Nigeria','description':'Applications open to Nigerian undergraduate interns','application_url':'https://example.com/job'},True)
        self.assertEqual(d,'eligible');self.assertEqual(m['pay_status'],'unconfirmed')
    def test_hybrid_lagos(self):
        d,r,m=evaluate({'title':'Research Intern','location':'Lagos Nigeria Hybrid','description':'Undergraduate internship','application_url':'https://example.com/job'},True)
        self.assertEqual(d,'eligible');self.assertEqual(m['arrangement'],'hybrid');self.assertEqual(m['state'],'Lagos')
    def test_foreign_hybrid_never_published(self):
        d,_,_=evaluate({'title':'Research Intern','location':'London Hybrid','description':'Undergraduate internship','application_url':'https://example.com/job'},True)
        self.assertEqual(d,'reject')
    def test_remote_us_only_not_published(self):
        d,_,_=evaluate({'title':'Research Intern','location':'Remote, United States','description':'Undergraduate internship. US only','application_url':'https://example.com/job'},True)
        self.assertNotEqual(d,'eligible')
    def test_foreign_onsite(self):
        decision,_,_=evaluate({'title':'Research Intern','location':'Las Vegas, NV','description':'Paid internship, monthly salary 90000','application_url':'https://example.com/job'},True)
        self.assertEqual(decision,'hold')
if __name__ == '__main__': unittest.main()

class MoreLocationTests(unittest.TestCase):
    def test_unknown_pay_with_proven_nigeria_remote(self):
        d,r,m=evaluate({'title':'Writing Intern','location':'Remote Nigeria','description':'Undergraduate internships', 'application_url':'https://jobs.lever.co/example/123'},True)
        self.assertEqual(d,'eligible'); self.assertEqual(m['pay_status'],'unconfirmed')
    def test_foreign_remote_without_nigeria_evidence_held(self):
        d,_,_=evaluate({'title':'Writing Intern','location':'Remote Berlin','description':'Entry level internship', 'application_url':'https://jobs.lever.co/example/123'},True)
        self.assertNotEqual(d,'eligible')
    def test_foreign_onsite_excluded(self):
        d,_,_=evaluate({'title':'Research Intern','location':'On-site London','description':'Undergraduate internship','application_url':'https://jobs.lever.co/example/123'},True)
        self.assertNotEqual(d,'eligible')

class ScreeningRegressionTests(unittest.TestCase):
    def test_manager_description_mentions_interns_but_requires_5_to_7_years(self):
        d,reason,_=evaluate({'title':'Early Careers Talent Acquisition Specialist',
                             'location':'Remote, Lagos, Nigeria',
                             'description':'Coordinate interns. Qualifications: 5-7 years of talent acquisition experience.',
                             'application_url':'https://job-boards.greenhouse.io/example/jobs/1'},True)
        self.assertEqual(d,'reject')
        self.assertEqual(reason,'experience_over_two_years')
    def test_lever_structured_workplace_type_remote(self):
        d,_,meta=evaluate({'title':'Research Assistant','location':'Nigeria', 'workplace_type':'remote',
                          'description':'Undergraduate applicants welcome',
                          'application_url':'https://jobs.lever.co/example/1'},True)
        self.assertEqual(d,'eligible');self.assertEqual(meta['arrangement'],'remote')
    def test_unrelated_intern_mention_is_not_entry_level_proof(self):
        d,reason,_=evaluate({'title':'Talent Acquisition Specialist','location':'Remote Nigeria',
                             'description':'You will lead internships for students and organize campus events.',
                             'application_url':'https://jobs.lever.co/example/2'},True)
        self.assertEqual(d,'eligible');self.assertEqual(reason,'evidence_sufficient')
    def test_unknown_pay_remains_eligible(self):
        d,_,meta=evaluate({'title':'Content Writer','location':'Remote Nigeria',
                          'description':'Open to Nigerian applicants.','application_url':'https://jobs.lever.co/example/3'},True)
        self.assertEqual(d,'eligible');self.assertEqual(meta['pay_status'],'unconfirmed')
    def test_foreign_hybrid_structured_never_publishes(self):
        d,_,_=evaluate({'title':'Editing Assistant','location':'Madrid Spain','workplace_type':'hybrid',
                         'description':'Student opportunity','application_url':'https://jobs.lever.co/example/4'},True)
        self.assertEqual(d,'reject')

class ExpandedBeginnerEvidenceTests(unittest.TestCase):
    def test_customer_service_agent(self):
        d,_,m=evaluate({'title':'Customer Service Agent', 'location':'Remote Nigeria', 'description':'Nigerian applicants welcome', 'application_url':'https://jobs.lever.co/demo/1'},True)
        self.assertEqual(d,'eligible')
        self.assertEqual(m['pay_status'],'unconfirmed')
    def test_required_experience_still_rejected(self):
        d,_,_=evaluate({'title':'Operations Assistant','location':'Remote Nigeria','description':'Required: 5-7 years of relevant experience.', 'application_url':'https://jobs.lever.co/demo/2'},True)
        self.assertEqual(d,'reject')
    def test_preferred_experience_above_two_rejected(self):
        d,_,_=evaluate({'title':'Operations Assistant','location':'Remote Nigeria','description':'3 years experience preferred. Undergraduates may apply.', 'application_url':'https://jobs.lever.co/demo/3'},True)
        self.assertEqual(d,'reject')
    def test_overseas_onsite_remains_blocked(self):
        d,_,_=evaluate({'title':'Operations Assistant','location':'Hybrid Madrid Spain','description':'Students may apply', 'application_url':'https://jobs.lever.co/demo/4'},True)
        self.assertNotEqual(d,'eligible')

class RemoteEvidenceTests(unittest.TestCase):
    def test_mention_of_nigerian_customers_does_not_prove_eligibility(self):
        d,_,_=evaluate({'title':'Research Intern','location':'Remote Poland','description':'Our Nigerian customers love our product.', 'application_url':'https://jobs.lever.co/demo/5'},True)
        self.assertNotEqual(d,'eligible')
    def test_explicit_nigerian_candidates_abroad_remote(self):
        d,_,m=evaluate({'title':'Research Intern','location':'Remote Poland','description':'Candidates based in Nigeria may apply.', 'application_url':'https://jobs.lever.co/demo/6'},True)
        self.assertEqual(d,'eligible');self.assertEqual(m['arrangement'],'remote')

class DepartmentResearchCoverageTests(unittest.TestCase):
    def test_economics_gets_general_research(self):
        self.assertIn('research', career_slugs('Economics'))
    def test_political_science_gets_general_research(self):
        self.assertIn('research', career_slugs('Political Science'))
    def test_english_gets_general_research(self):
        self.assertIn('research', career_slugs('English Language'))
    def test_explicit_on_site_description_for_lagos(self):
        d,_,m=evaluate({'title':'Field Research Assistant', 'location':'Lagos Nigeria', 'description':'This role is on-site in Lagos. Nigerian undergraduates may apply.', 'application_url':'https://jobs.lever.co/demo/7'}, True)
        self.assertEqual(d,'eligible');self.assertEqual(m['arrangement'],'onsite')

class BroadCareerPublicationTests(unittest.TestCase):
    def test_general_role_without_junior_keyword_can_publish(self):
        d, reason, m = evaluate({'title':'Programme Officer', 'location':'Lagos, Nigeria Hybrid',
                                 'description':'Work in the education sector. Compensation not listed.',
                                 'application_url':'https://jobs.lever.co/demo/100'}, True)
        self.assertEqual((d, reason), ('eligible','evidence_sufficient'))
        self.assertEqual(m['pay_status'], 'unconfirmed')
        self.assertEqual(m['arrangement'], 'hybrid')
    def test_foreign_general_role_remains_held_without_nigeria_authorization(self):
        d, reason, _ = evaluate({'title':'Content Strategist','location':'Remote, France',
                                 'description':'Open remote position',
                                 'application_url':'https://jobs.lever.co/demo/101'}, True)
        self.assertEqual((d, reason), ('hold','remote_nigeria_eligibility_unproven'))
    def test_non_nigerian_hybrid_remains_rejected(self):
        d, reason, _ = evaluate({'title':'Programme Officer','location':'Hybrid, Berlin Germany',
                                 'description':'Role in Berlin',
                                 'application_url':'https://jobs.lever.co/demo/102'}, True)
        self.assertEqual((d, reason), ('reject','non_nigerian_onsite_or_hybrid'))
    def test_three_year_mandatory_experience_remains_excluded(self):
        d, reason, _ = evaluate({'title':'Programme Officer','location':'Remote, Nigeria',
                                 'description':'Minimum 5 years of professional experience required',
                                 'application_url':'https://jobs.lever.co/demo/103'}, True)
        self.assertEqual((d, reason), ('reject','experience_over_two_years'))

class StrictTwoYearAndOwnerBlockTests(unittest.TestCase):
    def _job(self, title='Content Writer', desc='', employer='Demo'):
        return {'title':title,'employer':employer,'location':'Remote Nigeria','description':desc,
                'application_url':'https://jobs.lever.co/demo/777'}
    def test_copywriter_3_plus_professional(self):
        d,r,_=evaluate(self._job(desc='Requirements: 3+ years of professional copywriting experience, preferably in an agency.'),True)
        self.assertEqual((d,r),('reject','experience_over_two_years'))
    def test_range_one_to_three(self):
        d,r,_=evaluate(self._job(desc='Seeking 1–3 years of relevant experience.'),True)
        self.assertEqual((d,r),('reject','experience_over_two_years'))
    def test_preferred_three_also_excluded(self):
        d,r,_=evaluate(self._job(desc='3 years experience preferred.'),True)
        self.assertEqual((d,r),('reject','experience_over_two_years'))
    def test_two_years_allowed(self):
        d,_,_=evaluate(self._job(desc='Requires 2 years of experience.'),True)
        self.assertEqual(d,'eligible')
    def test_one_to_two_allowed(self):
        d,_,_=evaluate(self._job(desc='1-2 years work experience required.'),True)
        self.assertEqual(d,'eligible')
    def test_three_years_written_out(self):
        d,_,_=evaluate(self._job(desc='A minimum of three years professional experience.'),True)
        self.assertEqual(d,'reject')
    def test_employer_blacklist(self):
        for title in ('Copywriter','Fraud Investigation Officer','Engineering Relations Partner'):
            with self.subTest(title=title):
                d,r,_=evaluate(self._job(title=title,employer='Moniepoint'),True)
                self.assertEqual((d,r),('reject','owner_blocked'))
    def test_unrelated_employer_copywriter_not_blacklisted(self):
        d,_,_=evaluate(self._job(title='Copywriter',employer='Other Employer'),True)
        self.assertEqual(d,'eligible')
    def test_igbo_writer_role_still_eligible(self):
        d,_,_=evaluate(self._job(title='AI Training for Igbo Writers',employer='Remotasks',desc='Applicants in Nigeria welcome.'),True)
        self.assertEqual(d,'eligible')
