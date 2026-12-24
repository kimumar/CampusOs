from django.test import SimpleTestCase
from .ai_review_import034 import classify_eligibility, validate_record

class NigeriaEligibilityStatusTests(SimpleTestCase):
    def test_unknown_is_potential_not_confirmed(self):
        self.assertEqual(classify_eligibility({'location':'Remote','source_evidence':'Remote AI annotation contract'}),'potential')
    def test_nigeria_confirmed(self):
        self.assertEqual(classify_eligibility({'location':'Remote - Nigeria','source_evidence':'Applicants in Nigeria invited'}),'confirmed')
    def test_exclusion_overrides_remote(self):
        self.assertEqual(classify_eligibility({'location':'Remote','source_evidence':'This position is US only'}),'excluded')
    def test_generic_signup_is_not_vacancy(self):
        with self.assertRaises(ValueError):
            validate_record({'platform':'micro1','title':'AI work','external_id':'x','application_url':'https://www.micro1.ai/experts','source_evidence':'Remote'})
    def test_potential_candidate_can_be_queued_for_review(self):
        result=validate_record({'platform':'micro1','title':'AI Annotation Specialist','external_id':'x','application_url':'https://jobs.micro1.ai/roles/abc','source_evidence':'Remote role; no country restriction listed'})
        self.assertIn('potential',result['description'])

    def test_east_africa_is_not_nigeria_confirmation(self):
        self.assertNotEqual(classify_eligibility({'location':'Remote East Africa','source_evidence':'Remote role'}),'confirmed')
    def test_mention_is_not_confirmation(self):
        self.assertNotEqual(classify_eligibility({'location':'Remote','source_evidence':'Check whether Nigeria is supported'}),'confirmed')

    def test_unpublished_restrictions_are_not_worldwide_evidence(self):
        for evidence in ('No country restrictions are listed', 'No country restriction specified',
                         'No country restrictions were mentioned', 'No explicit country restrictions published'):
            with self.subTest(evidence=evidence):
                self.assertEqual(classify_eligibility({'location':'Remote','source_evidence':evidence}), 'potential')

    def test_affirmative_worldwide_evidence_remains_confirmed(self):
        for evidence in ('Applicants worldwide are welcome', 'Open to all countries', 'No country restrictions'):
            with self.subTest(evidence=evidence):
                self.assertEqual(classify_eligibility({'location':'Remote','source_evidence':evidence}), 'confirmed')

    def test_exclusion_still_overrides_worldwide_evidence(self):
        self.assertEqual(classify_eligibility({'location':'Remote','source_evidence':'Applicants worldwide are welcome. This position is US only'}), 'excluded')
