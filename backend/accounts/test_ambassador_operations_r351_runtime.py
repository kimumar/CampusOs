"""Isolated test cases for existing recruitment/role and owner aggregate services."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase
from django.utils import timezone
from cwic.models import University, Department, AcademicUnit, AcademicMembership, DomainEvent
from cwic.membership055c import transition as scope_transition
from .models import (StudentUser, AmbassadorAppointmentM12, GrowthConsentM03,
                     GrowthCampaignM03, GrowthCampaignAttributionM03, StudentReferralAttribution)
from . import community_ambassador_m48a as community, recruitment_m12 as recruitment
from .community_ambassador_rules_m48a import CONSENT_VERSION, CONSENT_SHA256
from .business_m09 import appoint, publish, respond
from .business_rules_m09 import defaults
from .ambassador_roster_m12 import invite_selected
from .ambassador_lifecycle_m12 import transition, graduate_member
from .community_growth_m48c import institution_report


class AmbassadorOperationsR351(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner=StudentUser.objects.create_superuser(email='owner-r351amb@example.test',password='SyntheticOnlyR351!')
        cls.a=StudentUser.objects.create_user(email='a-r351amb@example.test',password='SyntheticOnlyR351!',email_verified=True)
        cls.b=StudentUser.objects.create_user(email='b-r351amb@example.test',password='SyntheticOnlyR351!',email_verified=True)
        cls.c=StudentUser.objects.create_user(email='c-r351amb@example.test',password='SyntheticOnlyR351!',email_verified=True)
        cls.uni=University.objects.create(code='r351amb-u',name='Synthetic campus')
        cls.second=University.objects.create(code='r351amb-v',name='Second campus')
        dept=Department.objects.create(code='r351amb-d',name='Synthetic department')
        cls.unit=AcademicUnit.objects.create(university=cls.uni,department=dept,faculty='Science')
        cls.other_unit=AcademicUnit.objects.create(university=cls.second,department=dept,faculty='Science')
        for user in (cls.a,cls.b,cls.c):AcademicMembership.objects.create(user=user,unit=cls.unit,verified=True,level='100')
        policy=defaults();policy['founding_university_ids']=[cls.uni.pk,cls.second.pk];policy['reserve_positions']=2
        publish(cls.owner,policy,'Reviewed synthetic founding policy',0)

    def enroll(self,user):
        return community.join(user,CONSENT_VERSION,CONSENT_SHA256,True)

    def configure(self):
        for uni in (self.uni,self.second):
            community.configure(self.owner,uni.pk,'Synthetic region',3,True,'Reviewed community cohort',0)

    def select(self,user,role):
        app=recruitment.apply(user,role,'Synthetic application',True)
        recruitment.review(self.owner,app.pk,'shortlisted',80,'Screened',False)
        return recruitment.review(self.owner,app.pk,'selected',90,'Owner verified age and campus',True)

    def test_reviewed_selection_reserves_exact_role_and_ended_seat_released(self):
        app=self.select(self.a,'lead')
        with self.assertRaises(ValueError):invite_selected(self.owner,app.pk,'growth','Wrong role')
        with self.assertRaises(ValueError):appoint(self.owner,self.b.pk,'lead','Cannot displace pending selection')
        with self.assertRaises(PermissionError):invite_selected(self.b,app.pk,'lead','Not owner')
        ap=invite_selected(self.owner,app.pk,'lead','Reviewed agreement')
        with self.assertRaises(ValueError):invite_selected(self.owner,app.pk,'lead','Duplicate')
        transition(self.owner,ap.pk,'end','Service ended')
        successor=self.select(self.b,'lead')
        invited=invite_selected(self.owner,successor.pk,'lead','Reviewed successor')
        app.refresh_from_db();ap.refresh_from_db();self.assertEqual(app.state,'selected');self.assertEqual(ap.state,'ended')
        self.assertEqual(invited.user_id,self.b.pk)

    def test_owner_can_release_uninvited_selection_only(self):
        app=self.select(self.a,'lead')
        with self.assertRaises(PermissionError):recruitment.review(self.b,app.pk,'rejected',90,'Unauthorized',True)
        recruitment.review(self.owner,app.pk,'rejected',90,'Reviewed candidate withdrawal',True)
        app.refresh_from_db();self.assertEqual(app.state,'rejected')
        next_app=self.select(self.b,'lead')
        invite_selected(self.owner,next_app.pk,'lead','Reviewed agreement')
        with self.assertRaises(ValueError):recruitment.review(self.owner,next_app.pk,'rejected',90,'Must use appointment lifecycle',True)
        next_app.refresh_from_db();self.assertEqual(next_app.state,'selected')

    def test_alumni_atomic_founder_close_and_independent_access_preserved(self):
        self.configure();member=self.enroll(self.a)
        ap=appoint(self.owner,self.a.pk,'lead','Agreement')
        respond(self.a,ap.pk,ap.agreement_digest)
        until=timezone.now()+timedelta(days=15)
        transition(self.owner,ap.pk,'activate','Owner reviewed service',until)
        self.a.refresh_from_db();self.a.complimentary_lifetime=True;self.a.save(update_fields=['complimentary_lifetime'])
        with self.assertRaises(ValueError):graduate_member(self.owner,member.pk,member.revision+1,'Stale action')
        ap.refresh_from_db();self.assertEqual(ap.state,'active')
        with patch('accounts.ambassador_lifecycle_m12.transition',side_effect=RuntimeError('synthetic failure')):
            with self.assertRaises(RuntimeError):graduate_member(self.owner,member.pk,member.revision,'Graduation rollback')
        member.refresh_from_db();self.assertEqual(member.state,'active')
        graduate_member(self.owner,member.pk,member.revision,'Verified graduation')
        member.refresh_from_db();ap.refresh_from_db();self.a.refresh_from_db()
        self.assertEqual(member.state,'alumni');self.assertEqual(ap.state,'ended')
        self.assertTrue(self.a.complimentary_lifetime);self.assertIsNone(self.a.ambassador_until)
        with self.assertRaises(ValueError):appoint(self.owner,self.a.pk,'lead','Alumni denied')

    def test_official_scope_change_releases_roles_without_recreating_membership(self):
        self.configure();old=self.enroll(self.a)
        community.lifecycle(self.owner,old.pk,'assign',old.revision,'Reviewed','lead','campus')
        binding=AcademicMembership.objects.get(user=self.a)
        scope_transition(actor=self.owner,member_id=binding.pk,unit=self.other_unit,level='100',verified=True,reason='Reviewed transfer')
        old.refresh_from_db();self.assertEqual((old.state,old.role),('withdrawn',''))
        fresh=self.enroll(self.a);self.assertNotEqual(old.pk,fresh.pk)
        self.assertEqual(fresh.cohort.university_id,self.second.pk)
        community.suspend(self.owner,fresh.pk,'Reviewed suspension')
        scope_transition(actor=self.owner,member_id=binding.pk,unit=self.unit,level='100',verified=True,reason='Reviewed return')
        fresh.refresh_from_db();self.assertEqual(fresh.state,'suspended')
        with self.assertRaises(ValueError):self.enroll(self.a)

    def test_invalid_and_reciprocal_registration_referrals_never_bind_policy(self):
        from .referral_binding_m13 import register_referral
        from .models import ReferralPolicyBindingM13
        self.b.is_active=False;self.b.save(update_fields=['is_active'])
        self.assertIsNone(register_referral(self.a,self.b))
        self.assertFalse(StudentReferralAttribution.objects.filter(user=self.a).exists())
        self.assertIsNone(register_referral(self.a,self.owner))
        self.b.is_active=True;self.b.save(update_fields=['is_active'])
        valid=register_referral(self.b,self.a)
        self.assertIsNotNone(valid)
        with self.assertRaises(ValueError):register_referral(self.a,self.b)
        self.assertEqual(ReferralPolicyBindingM13.objects.count(),1)
        self.assertFalse(StudentReferralAttribution.objects.filter(user=self.a).exists())

    def test_current_founder_and_acquisition_overlap_are_nonfinancial(self):
        now=timezone.now();ap=appoint(self.owner,self.a.pk,'lead','Reviewed agreement')
        respond(self.a,ap.pk,ap.agreement_digest);transition(self.owner,ap.pk,'activate','Reviewed service',now+timedelta(days=1))
        GrowthConsentM03.objects.create(user=self.a,opted_in=True,consent_changed_at=now-timedelta(days=1),last_activity_at=now,next_review_at=now)
        campaign=GrowthCampaignM03.objects.create(code='2'*32,promoter=self.a,unit=self.unit,level='100',role='ambassador',title='Test',expires_at=now+timedelta(days=1))
        StudentReferralAttribution.objects.create(user=self.b,referrer=self.a)
        StudentReferralAttribution.objects.create(user=self.c,referrer=self.b)
        GrowthCampaignAttributionM03.objects.create(user=self.b,campaign=campaign)
        GrowthCampaignAttributionM03.objects.create(user=self.c,campaign=campaign)
        v=institution_report(self.owner,self.uni.code,timezone.now())
        self.assertEqual(v['acquisition_overlap']['distinct_accounts'],2)
        self.assertEqual(v['acquisition_overlap']['same_promoter'],1)
        self.assertEqual(v['acquisition_overlap']['different_promoters'],1)
        self.assertFalse(v['acquisition_overlap']['financial_credit'])
        self.assertEqual(v['founding_review']['active_service_activity']['observed_accounts'],1)
        self.assertEqual(v['founding_review']['active_service_activity']['activity_unknown'],0)
        self.assertEqual(v['founding_review']['expired_or_ineligible_active_records'],0)
        stale=institution_report(self.owner,self.uni.code,now+timedelta(days=2))
        self.assertEqual(stale['founding_review']['expired_or_ineligible_active_records'],1)
        self.assertEqual(stale['founding_review']['active_service_activity']['eligible_accounts'],0)
        wrong=institution_report(self.owner,self.second.code,timezone.now())
        self.assertEqual(wrong['acquisition_overlap']['distinct_accounts'],0)
        self.assertEqual(wrong['founding_review']['open_records'],0)
