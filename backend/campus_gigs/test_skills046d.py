from django.test import SimpleTestCase
from .skills046d import extract_skills,RELATED
class SkillEvidence046dTests(SimpleTestCase):
    def test_requirements_and_preferences(self):
        result={r['skill']:r['level'] for r in extract_skills('Query relational databases required. Create dashboards preferred. Python not required.')}
        self.assertEqual(result,{'SQL':'required','Data visualization':'preferred'})
    def test_related_not_identical(self):
        self.assertIn('Tableau',RELATED['Power BI'])
        self.assertNotIn('Power BI',[r['skill'] for r in extract_skills('Tableau required.')])
