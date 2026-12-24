import unittest
from datetime import datetime,timezone
from campus_gigs.discovery_open_feeds import (
    normalize_himalayas, normalize_remotive, himalayas_eligible, collect_extended,fetch
)
from campus_gigs.auto_rules import evaluate, explicitly_excludes_nigeria

class OpenApiTest(unittest.TestCase):
    def him(self, **overrides):
        d=dict(guid='https://himalayas.app/companies/acme/jobs/assistant',title='Research Assistant',
               companyName='Acme',locationRestrictions=[{'alpha2':'NG','name':'Nigeria'}],
               timezoneRestrictions=[],applicationLink='https://himalayas.app/companies/acme/jobs/assistant',
               seniority=['Entry-level'],description='Remote role, based in Nigeria. 1 year of professional experience.',
               expiryDate=4102444800)
        d.update(overrides);return d
    def test_ng_country(self):self.assertTrue(himalayas_eligible(self.him()))
    def test_worldwide_allowed(self):self.assertTrue(himalayas_eligible(self.him(locationRestrictions=[])))
    def test_us_only_blocked(self):self.assertFalse(himalayas_eligible(self.him(locationRestrictions=[{'alpha2':'US'}])))
    def test_missing_countries_blocked(self):self.assertFalse(himalayas_eligible(self.him(locationRestrictions=None)))
    def test_wrong_timezone_blocked(self):self.assertFalse(himalayas_eligible(self.him(timezoneRestrictions=['UTC-7'])))
    def test_ng_timezone_allowed(self):self.assertTrue(himalayas_eligible(self.him(timezoneRestrictions=['UTC+01:00'])))
    def test_expired_blocked(self):self.assertIsNone(normalize_himalayas(self.him(expiryDate=946684800)))
    def test_senior_blocked(self):self.assertIsNone(normalize_himalayas(self.him(seniority=['Senior'])))
    def test_himalayas_accept(self):
        job=normalize_himalayas(self.him())
        self.assertEqual(evaluate(job, reuse_permitted=True)[0],'eligible')
    def test_three_years_rejected(self):
        job=normalize_himalayas(self.him(description='You must have 3+ years of relevant professional experience.'))
        self.assertEqual(evaluate(job,reuse_permitted=True)[0],'reject')
    def test_undisclosed_salary_unconfirmed(self):
        job=normalize_himalayas(self.him())
        self.assertEqual(evaluate(job,reuse_permitted=True)[2]['pay_status'],'unconfirmed')
    def test_remotive_worldwide(self):
        job=normalize_remotive(dict(id=12,title='Data Annotator',company_name='Example',url='https://remotive.com/remote-jobs/example',candidate_required_location='Worldwide',description='Remote, no experience needed'))
        self.assertEqual(evaluate(job,reuse_permitted=True)[0],'eligible')
    def test_remotive_us_only(self):
        self.assertIsNone(normalize_remotive(dict(id=3,title='Data',company_name='Example',url='https://remotive.com/x',candidate_required_location='USA Only')))
    def test_philippines_only_overrides_worldwide(self):
        listing=self.him(locationRestrictions=[],description='Job opening exclusive only to Filipino locals! Remote work.')
        self.assertIsNone(normalize_himalayas(listing))
    def test_latam_location_overrides_worldwide(self):
        listing=self.him(locationRestrictions=[],description='Location: Remote - experts based in Latin America and the Caribbean. Selected countries include: Argentina, Brazil, Mexico.')
        self.assertIsNone(normalize_himalayas(listing))
    def test_remotive_foreign_only_overrides_region(self):
        listing=dict(id=99,title='Video annotator',company_name='Example',url='https://remotive.com/jobs/99',candidate_required_location='Worldwide',description='Only accepting applicants from the Philippines.')
        self.assertIsNone(normalize_remotive(listing))
    def test_description_foreign_only_rejected_in_general_gate(self):
        job={'title':'Video annotator','employer':'Example','location':'Remote, worldwide','workplace_type':'remote','application_url':'https://example.com/apply','description':'Job opening exclusive only to Filipino locals'}
        self.assertEqual(evaluate(job,reuse_permitted=True)[:2],('reject','nigeria_excluded'))
    def test_no_false_block_for_language(self):
        self.assertFalse(explicitly_excludes_nigeria('Looking for Filipino language annotators. Open to Nigerians and worldwide applicants.'))
    def test_explicit_philippines_only(self):
        self.assertTrue(explicitly_excludes_nigeria('Applicants must be based in the Philippines.'))
    def test_latam_only(self):
        self.assertTrue(explicitly_excludes_nigeria('Location: Remote - experts based in Latin America and the Caribbean.'))
    def test_worldwide_without_exclusion_still_eligible(self):
        self.assertIsNotNone(normalize_himalayas(self.him(locationRestrictions=[],description='Remote worldwide; no experience required.')))
    def test_collect_marks_excluded_for_deactivation(self):
        listing=self.him(locationRestrictions=[],description='Job opening exclusive only to Filipino locals!')
        def f(url):
            if 'himalayas' in url:return {'jobs':[listing]}
            return {'jobs':[]}
        result=collect_extended(fetcher=f,max_pages=1)
        self.assertEqual(len(result['candidates']),0)
        self.assertEqual(result['excluded'][0]['source_id'],listing['guid'])

    def test_invalid_api_endpoint(self):
        with self.assertRaises(ValueError):fetch('https://example.org/a')
    def test_collection_independent_errors(self):
        def f(url):
            if 'himalayas' in url:return {'jobs':[self.him()]}
            raise ValueError('upstream timeout')
        result=collect_extended(fetcher=f,max_pages=1)
        self.assertEqual(len(result['candidates']),1)
        self.assertEqual(len(result['errors']),1)
    def test_no_full_descriptions_in_database_payload(self):
        job=normalize_himalayas(self.him(description='<b>Secret detailed content</b>'))
        self.assertNotIn('Secret detailed content',job['title'])
        self.assertNotIn('Secret detailed content',job['location'])
if __name__=='__main__':unittest.main()
