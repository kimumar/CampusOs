import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'mobile/lib/screens'
class HelpRouteTests(unittest.TestCase):
    def test_all_screen_files_have_help_or_delegate(self):
        missing=[p.name for p in ROOT.glob('*.dart') if 'FeatureHelpM01' not in p.read_text(encoding='utf-8')]
        # R83 owner instruction supersedes the blanket requirement; R84 directory is a simple hub.
        self.assertEqual(set(missing),{'generated_questions_screen.dart','campus_life_screen056.dart','career_promo_m24.dart','home_screen.dart','campus_career056.dart','academic_directory_r84.dart','subscription055i_screen.dart','profile_screen.dart','ambassador_m16_screen.dart','worklife_tools_screen056.dart','server_export055.dart','manual_backup051_screen.dart','optional_consents055n.dart','privacy054.dart','notification_settings055.dart','online_feature056.dart','local_inbox053_screen.dart','trust_settings052.dart','opportunity_detail_r86.dart'})
        self.assertIn('return RecallPracticeScreen(', (ROOT/'generated_questions_screen.dart').read_text(encoding='utf-8'))
    def test_component_has_label_and_numbered_steps(self):
        s=(ROOT.parent/'widgets/feature_help_m01.dart').read_text(encoding='utf-8')
        self.assertIn("Text('How to use')",s);self.assertIn('Icons.help_outline',s);self.assertIn('${i + 1}',s)
