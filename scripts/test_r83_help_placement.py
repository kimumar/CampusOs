"""Owner-approved R83 exclusion source checks; native rendering not exercised."""
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'mobile/lib/screens'
class HelpPlacement(unittest.TestCase):
    def test_account_screens_excluded(self):
        for name in ('profile_screen','subscription055i_screen','ambassador_m16_screen','trust_settings052','privacy054','manual_backup051_screen','server_export055','notification_settings055','optional_consents055n','local_inbox053_screen'):
            with self.subTest(name=name):
                self.assertNotIn('FeatureHelpM01', (ROOT/(name+'.dart')).read_text())
    def test_job_details_excluded_but_gigs_and_cv_retained(self):
        s=(ROOT/'campus_gigs_screen.dart').read_text()
        self.assertNotIn('FeatureHelpM01(feature: "Job details"',s)
        self.assertIn("FeatureHelpM01(feature: 'Campus Gigs'",s)
        self.assertIn('FeatureHelpM01(feature: "Quick CV Builder"',s)
    def test_profile_policy_feeds_excluded(self):
        s=(ROOT/'campus_network050.dart').read_text()
        self.assertIn("if (widget.path != 'policies/' && widget.path != 'notices/') FeatureHelpM01",s)
    def test_restricted_profile_and_trial_excluded(self):
        s=(ROOT/'restricted_campus_home.dart').read_text()
        self.assertNotIn("feature: 'Account access'",s)
        self.assertNotIn("feature: 'Trial identity review'",s)
        self.assertIn("feature: 'Free GPA calculator'",s)
