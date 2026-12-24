"""Cover diverse Nigerian university subject families without database-per-department rows."""
from django.test import SimpleTestCase
from campus_gigs.department_matching import career_slugs
class NigerianDepartmentCoverageTests(SimpleTestCase):
    def test_across_faculties(self):
        cases={
            "Economics": "economic-research",
            "Political Science": "governance",
            "English and Literary Studies": "editing",
            "Physics": "laboratory",
            "Veterinary Medicine": "health-programmes",
            "Agricultural Extension": "agriculture",
            "Mass Communication": "communications",
            "Quantity Surveying": "planning",
            "Software Engineering": "software",
            "Educational Management": "education",
            "Accounting": "accounting",
            "Law": "legal",
        }
        for dept,expected in cases.items():
            with self.subTest(dept=dept):self.assertIn(expected,career_slugs(dept))
    def test_unknown_department_retains_general_feed(self):
        self.assertIn("general",career_slugs("New Interdisciplinary Studies"))
