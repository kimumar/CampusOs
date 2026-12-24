import unittest
from campus_gigs.auto_rules import evaluate, worldwide_hiring_evidence
class WorldwideSecondPassTests(unittest.TestCase):
    def job(self,description,**kw):
        j=dict(title='Data Annotation Specialist', employer='Example',location='Remote',workplace_type='remote',application_url='https://example.org/jobs/123',description=description)
        j.update(kw);return j
    def test_applications_any_country(self):
        self.assertEqual(evaluate(self.job('We accept applicants from any country. One year experience.'),True)[0],'eligible')
    def test_candidates_worldwide(self):
        self.assertEqual(evaluate(self.job('Candidates worldwide are welcome. No experience necessary.'),True)[0],'eligible')
    def test_work_from_any_country(self):
        self.assertEqual(evaluate(self.job('This position lets you work from any country. 0-2 years of experience.'),True)[0],'eligible')
    def test_global_company_not_enough(self):
        self.assertEqual(evaluate(self.job('We are a global company with global customers.'),True)[:2],('hold','remote_nigeria_eligibility_unproven'))
    def test_foreign_only_overrides_worldwide(self):
        self.assertNotEqual(evaluate(self.job('Candidates worldwide welcome, but only Filipino locals may apply.'),True)[0],'eligible')
    def test_three_years_still_blocked(self):
        self.assertEqual(evaluate(self.job('We accept applicants from any country. Requires 3+ years professional experience.'),True)[0],'reject')
    def test_onsite_outside_nigeria_still_blocked(self):
        self.assertEqual(evaluate(self.job('Applicants from any country',workplace_type='onsite',location='London, UK'),True)[0],'reject')
    def test_narrow_audience(self):
        self.assertFalse(worldwide_hiring_evidence('We have offices worldwide and customers from any country.'))
if __name__=='__main__':unittest.main()
