from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from cwic.models import University, Department, AcademicUnit, AcademicMembership, RepresentativeGrant
from .models import StudentUser, GrowthCampaignM03, GrowthCampaignAttributionM03, StudentReferralAttribution
from .growth_campaigns_m03 import live_campaign, attribute_campaign
from types import SimpleNamespace

@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=False)
class CampaignRuntimeM03(TestCase):
    def setUp(self):
        self.promoter=StudentUser.objects.create_user(email='promoter@example.test',password='SyntheticOnlyM03!',email_verified=True)
        self.other=StudentUser.objects.create_user(email='invitee@example.test',password='SyntheticOnlyM03!',email_verified=True)
        uni=University.objects.create(code='campaign-u',name='Synthetic University')
        dep=Department.objects.create(code='campaign-d',name='Synthetic Department')
        self.unit=AcademicUnit.objects.create(university=uni,department=dep,faculty='Science')
        self.member=AcademicMembership.objects.create(user=self.promoter,unit=self.unit,verified=True,level='100')
        self.row=GrowthCampaignM03.objects.create(code='a'*32,promoter=self.promoter,unit=self.unit,level='100',role='ambassador',title='Synthetic campaign',expires_at=timezone.now()+timedelta(days=30),created_by=self.promoter)
        self.api=APIClient();self.api.force_authenticate(user=self.promoter)
    def act(self,action):return self.api.post('/api/v1/auth/growth/goals/',{'action':action,'id':self.row.pk},format='json')
    def test_consent_required_and_revoke(self):
        self.assertIsNone(live_campaign(self.row.code,timezone.now()))
        self.assertEqual(self.act('accept_campaign').status_code,200)
        self.assertIsNotNone(live_campaign(self.row.code,timezone.now()))
        self.assertEqual(self.act('leave_campaign').status_code,200)
        self.assertIsNone(live_campaign(self.row.code,timezone.now()))
    def test_owner_and_current_scope_required(self):
        self.api.force_authenticate(user=self.other);self.assertEqual(self.act('accept_campaign').status_code,409)
        self.api.force_authenticate(user=self.promoter);self.row.role='representative';self.row.save(update_fields=['role'])
        self.assertEqual(self.act('accept_campaign').status_code,409)
        RepresentativeGrant.objects.create(user=self.promoter,unit=self.unit,level='100',expires_at=timezone.now()+timedelta(days=30))
        self.assertEqual(self.act('accept_campaign').status_code,409)
        owner=StudentUser.objects.create_superuser(email='growth-owner@example.test',password='SyntheticOnlyM03!')
        from .owner_registry_r176 import configure_rep
        configure_rep(owner,{'user_id':str(self.promoter.pk),'unit_id':self.unit.pk,'level':'100','operation':'authorize','role':'principal','expires_at':(timezone.now()+timedelta(days=30)).isoformat()},'Reviewed synthetic representative')
        self.assertEqual(self.act('accept_campaign').status_code,200)
        self.member.verified=False;self.member.save(update_fields=['verified'])
        self.assertIsNone(live_campaign(self.row.code,timezone.now()))
    def test_attribution_separate_and_idempotent(self):
        self.act('accept_campaign');request=SimpleNamespace(session={'cw_growth_campaign':self.row.code})
        from django.db import transaction
        with transaction.atomic():
            attribute_campaign(request,self.other);attribute_campaign(request,self.other)
        self.assertEqual(GrowthCampaignAttributionM03.objects.count(),1)
        self.assertFalse(StudentReferralAttribution.objects.exists())
