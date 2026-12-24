import unittest
from cwic.incident_resume056 import incident_id,step_up_url,resume_url
class IncidentResumeRules056(unittest.TestCase):
    def test_fixed_destination(self):
        self.assertEqual(resume_url('0001'),'/control/security/incidents/?incident=1')
        self.assertEqual(step_up_url('2'),'/control/security/mfa/?step_up=1&incident=2')
    def test_reject_arbitrary_redirects_and_invalid_ids(self):
        for value in ('//evil.example','https://evil.example','1&next=evil','-1','0','1'*19,'１２','abc',None):
            self.assertEqual(incident_id(value),'');self.assertEqual(resume_url(value),'/control/')
