from django.test import SimpleTestCase
from .ai_review_import034 import validate_record
class AIReviewSafetyTests(SimpleTestCase):
    def test_requires_individual_job_evidence(self):
        with self.assertRaises(ValueError):validate_record({'platform':'micro1','title':'AI role','application_url':'https://www.micro1.ai/experts','external_id':'1'})
    def test_rejects_fake_external_application(self):
        with self.assertRaises(ValueError):validate_record({'platform':'Mercor','title':'Researcher','application_url':'https://scam.example/abc','external_id':'x','source_evidence':'official'})
    def test_validated_record_stays_unpublished(self):
        v=validate_record({'platform':'micro1','title':'Example role','application_url':'https://www.micro1.ai/experts/opportunities/example','external_id':'example','source_evidence':'URL requires manual eligibility review'})
        self.assertIn('Eligibility status: potential',v['description'])
