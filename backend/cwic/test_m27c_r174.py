from django.contrib.auth import get_user_model
from django.test import TestCase
from .models import University,AcademicMembership,InstitutionCampusR174,Opportunity
from .institution_registry_rules_r174 import load_rows
from .institution_targeting_r174 import matches_selection,cohort_report
from accounts.university_preference_m27a import selection,set_selection

class CanonicalRegistryR174(TestCase):
    def setUp(self):
        self.student=get_user_model().objects.create_user(email='registry174@example.test',password='test-pass',email_verified=True)
    def test_seed_alias_preference_and_isolation(self):
        row=load_rows()[0];u=University.objects.get(registry_key=row['key'])
        self.assertEqual(University.objects.filter(registry_key__isnull=False).count(),241)
        self.assertIn(u.pk,[x['id'] for x in selection(self.student,row['abbreviation'])['universities']])
        self.assertEqual(set_selection(self.student,u.pk),u.pk)
        self.assertFalse(AcademicMembership.objects.filter(user=self.student).exists())
        self.assertIsNone(set_selection(self.student,None))
        self.assertEqual(InstitutionCampusR174.objects.count(),0)
    def test_targeting_and_owner_privacy(self):
        u=University.objects.get(registry_key=load_rows()[0]['key'])
        general=Opportunity.objects.create(title='General',source_url='https://example.test/general',evidence='Reviewed')
        target=Opportunity.objects.create(title='Targeted',source_url='https://example.test/targeted',evidence='Reviewed')
        target.target_institutions.add(u)
        self.assertEqual(set(matches_selection(Opportunity.objects.all(),self.student)),{general})
        set_selection(self.student,u.pk)
        self.assertEqual(set(matches_selection(Opportunity.objects.all(),self.student)),{general,target})
        with self.assertRaises(PermissionError):cohort_report(self.student)
