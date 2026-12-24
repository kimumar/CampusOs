"""Staged disposable ORM acceptance for pre-commission reporting; never live data."""
from django.test import TestCase, override_settings
from django.utils import timezone
from datetime import timedelta
from cwic.models import AcademicMembership, AcademicUnit, Department, University, DomainEvent
from .models import StudentUser, StudentReferralAttribution, RewardLedgerEntryM14, StudentCommissionM01
from .community_incentive_m48c import attribution_risk_report, review_attribution_risk

@override_settings(CW_TRUST_ENABLED=False, CWIC_CANDIDATE_ENABLED=False)
class AttributionRiskR326(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='r326-owner@example.test',password='SyntheticR326!')
        self.uni=University.objects.create(code='r326-u',name='Test university')
        self.other=University.objects.create(code='r326-other',name='Other university')
        self.unit=AcademicUnit.objects.create(university=self.uni,department=Department.objects.create(code='r326-d',name='Test department'),faculty='Test')
        self.a=StudentUser.objects.create_user(email='r326-a@example.test',password='SyntheticR326!',email_verified=True)
        self.b=StudentUser.objects.create_user(email='r326-b@example.test',password='SyntheticR326!',email_verified=True)
        for user in (self.a,self.b): AcademicMembership.objects.create(user=user,unit=self.unit,verified=True,level='100')
    def test_precommission_scope_replay_and_correction(self):
        a=StudentReferralAttribution.objects.create(user=self.a,referrer=self.b)
        StudentReferralAttribution.objects.create(user=self.b,referrer=self.a)
        now=timezone.now()+timedelta(seconds=1)
        with self.assertRaises(PermissionError): attribution_risk_report(self.a,self.uni,now)
        self.assertEqual(attribution_risk_report(self.owner,self.other,now)['findings'],[])
        rows=attribution_risk_report(self.owner,self.uni,now)['findings']
        self.assertEqual(len(rows),2)
        f=next(r for r in rows if r['id']==a.pk)
        self.assertEqual(f['flags'],['reciprocal_invitation'])
        with self.assertRaises(ValueError): review_attribution_risk(self.owner,self.other,now,'direct',a.pk,f['witness'],0,'investigate','Synthetic reason')
        with self.assertRaises(ValueError): review_attribution_risk(self.owner,self.uni,now,'direct',a.pk,'0'*64,0,'investigate','Synthetic reason')
        review_attribution_risk(self.owner,self.uni,now,'direct',a.pk,f['witness'],0,'investigate','Synthetic reason')
        review_attribution_risk(self.owner,self.uni,now,'direct',a.pk,f['witness'],0,'investigate','Synthetic reason')
        f=next(r for r in attribution_risk_report(self.owner,self.uni,now)['findings'] if r['id']==a.pk)
        self.assertEqual(f['decision'],'investigate')
        review_attribution_risk(self.owner,self.uni,now,'direct',a.pk,f['witness'],f['review_revision'],'false_positive','Synthetic correction')
        self.assertEqual(DomainEvent.objects.filter(kind='business.attribution_risk_review_m48c').count(),2)
        self.assertEqual(StudentCommissionM01.objects.count(),0)
        self.assertEqual(RewardLedgerEntryM14.objects.count(),0)
