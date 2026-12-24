from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone
from cwic.models import University, Department, AcademicUnit, AcademicMembership
from .models import StudentUser, GrowthConsentM03, GrowthCampaignM03, GrowthCampaignAttributionM03
from .community_growth_m48c import institution_report

@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=False)
class GrowthReportR321(TestCase):
    def setUp(self):
        self.now=timezone.now(); self.owner=StudentUser.objects.create_superuser(email='owner-r321@example.test',password='SyntheticR321!')
        self.university=University.objects.create(code='report-r321',name='Test institution');d=Department.objects.create(code='d-r321',name='Test department');self.unit=AcademicUnit.objects.create(university=self.university,department=d,faculty='Test')
        self.a=self.student('a');self.b=self.student('b');self.c=self.student('c')
        GrowthConsentM03.objects.create(user=self.a,opted_in=True,consent_changed_at=self.now-timedelta(days=5),last_activity_at=self.now-timedelta(days=1),next_review_at=self.now)
        GrowthConsentM03.objects.create(user=self.b,opted_in=True,consent_changed_at=self.now-timedelta(days=40),last_activity_at=self.now-timedelta(days=31),next_review_at=self.now)
    def student(self,tag):
        u=StudentUser.objects.create_user(email=tag+'-r321@example.test',password='SyntheticR321!',email_verified=True)
        AcademicMembership.objects.create(user=u,unit=self.unit,verified=True,level='100');return u
    def test_denominators_and_unknown(self):
        v=institution_report(self.owner,self.university.code,self.now);self.assertEqual(v['accounts']['eligible_accounts'],3);self.assertEqual(v['accounts']['observed_accounts'],1);self.assertEqual(v['accounts']['activity_unknown'],1);self.assertIsNone(v['population_penetration'])
    def test_no_unauthorized_access(self):
        with self.assertRaises(PermissionError):institution_report(self.a,self.university.code,self.now)
    def test_canonical_attribution_self_exclusion(self):
        row=GrowthCampaignM03.objects.create(code='1'*32,promoter=self.a,unit=self.unit,level='100',role='ambassador',title='Test',expires_at=self.now+timedelta(days=1))
        GrowthCampaignAttributionM03.objects.create(user=self.a,campaign=row);GrowthCampaignAttributionM03.objects.create(user=self.b,campaign=row)
        v=institution_report(self.owner,self.university.code,timezone.now());self.assertEqual(v['attributed_registrations'],1);self.assertEqual(v['currently_bound_attributed'],1)
