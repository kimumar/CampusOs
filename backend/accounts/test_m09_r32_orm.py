"""Owner policy closure contracts. Native Django ORM tests, no provider network."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from django.core.exceptions import ValidationError
from .models import (StudentUser,CampusBusinessSettings,BusinessPolicyM09,
    BusinessPolicySyncM09,StudentReferralAttribution,PersonalPolicyActivationM13)
from .business_rules_m09 import defaults
from .business_m09 import publish,publish_owner_configuration,current
from .policy_runtime_m09 import (prospective_display,verify_publication,audit_effective,
    pricing_disclosure,CONSUMERS)
from .subscription055i import apply_policy,values,status
from .personal_policy_m13 import legacy_student_reward_allowed,public_terms
from .referral_binding_m13 import register_referral
from .scheduled_policy_m09_r31 import apply_due,last_result

@override_settings(DEBUG=False,CW_STUDENT_CASH_REFERRALS='disabled',CW_M13_PERSONAL_POLICY_ENABLED=False)
class M09R32Closure(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser('r32-owner@example.test','Synthetic-R32-Test!')
        self.ref=StudentUser.objects.create_user(email='r32-ref@example.test',email_verified=True)
        self.user=StudentUser.objects.create_user(email='r32-user@example.test',email_verified=True)
        self.local=CampusBusinessSettings.current()
    def publish(self,p=None):
        old,_=current()
        return publish_owner_configuration(self.owner,p or defaults(),'Synthetic verified publication',old.pk if old else 0)
    def test_canonical_display_with_drift_never_offers_stale_price(self):
        self.publish()
        self.local.refresh_from_db()
        self.local.monthly_price_ngn=1000
        self.local.save(update_fields=['monthly_price_ngn'])
        _,_,display=prospective_display(self.local)
        self.assertEqual(display.monthly_price_ngn,700)
        self.assertFalse(display.monthly_sales_enabled)
        self.assertEqual(self.local.monthly_price_ngn,1000)
        self.assertEqual(status(self.user,self.local)['monthly_price_ngn'],700)
        self.assertFalse(status(self.user,self.local)['monthly_sales_enabled'])
        self.assertIn('subscriptions',audit_effective()['actual_review'])
        self.local.refresh_from_db();self.assertFalse(self.local.monthly_sales_enabled)
    def test_publication_rejects_missing_acknowledgement_and_actual_drift(self):
        row=self.publish()
        self.assertEqual(verify_publication(row)['consumer_count'],len(CONSUMERS))
        BusinessPolicySyncM09.objects.filter(policy=row,consumer='legal').update(state='review')
        with self.assertRaises(ValueError):verify_publication(row)
    def test_postpublication_failure_rolls_back_all_revisions(self):
        before=self.publish();p=defaults();p['minimum_payout_kobo']=123456
        with patch('accounts.policy_runtime_m09.verify_publication',side_effect=ValueError('Synthetic failure')):
            with self.assertRaises(ValueError):self.publish(p)
        self.assertEqual(current()[0].pk,before.pk)
        self.assertEqual(BusinessPolicyM09.objects.count(),1)
        from .withdrawal_policy_m14 import active_minimum
        self.assertEqual(active_minimum()[1],100000)
    def test_legacy_write_cannot_mutate_approved_price(self):
        before=values(self.local);proposed=dict(before,monthly_price_ngn=1000)
        with self.assertRaises(ValidationError):apply_policy(self.owner,proposed,before,'Synthetic forbidden')
        self.local.refresh_from_db();self.assertEqual(self.local.monthly_price_ngn,700)
        revision=apply_policy(self.owner,dict(before,offline_hours=36),before,'Synthetic rollout')
        self.assertEqual(revision.after['offline_hours'],36)
        self.assertEqual(current()[1]['offline_hours'],36)
    def test_changed_cash_disabled_terms_never_fall_back_to_old_cash_schedule(self):
        old=register_referral(self.user,self.ref)
        p=defaults();p['ordinary_commissions']=[7500,12000];self.publish(p)
        buyer=StudentUser.objects.create_user(email='r32-new@example.test',email_verified=True)
        new=register_referral(buyer,self.ref)
        self.assertTrue(legacy_student_reward_allowed(old))
        self.assertFalse(legacy_student_reward_allowed(new))
        self.assertEqual(new.policy_binding_m13.configuration['ordinary_commissions'],[7500,12000])
        self.assertEqual(public_terms(self.ref)['cash_mode'],'disabled')
        self.assertEqual(PersonalPolicyActivationM13.objects.count(),0)
    def test_scheduled_failure_does_not_publish_or_reprice(self):
        old=self.publish();p=defaults();p['minimum_payout_kobo']=123456
        due=timezone.now()+timedelta(minutes=1)
        publish_owner_configuration(self.owner,p,'Synthetic scheduled failure',old.pk,due)
        with patch('django.utils.timezone.now',return_value=due+timedelta(seconds=1)),patch('accounts.policy_runtime_m09.verify_publication',side_effect=ValueError('Synthetic failure')):
            self.assertEqual(apply_due()['state'],'review')
        self.assertEqual(current()[0].pk,old.pk)
        self.assertEqual(last_result()['state'],'review')
    def test_publication_cannot_enable_disabled_cash_programme(self):
        self.publish()
        self.assertEqual(PersonalPolicyActivationM13.objects.count(),0)
        self.assertEqual(pricing_disclosure()['monthly_kobo'],70000)

    def test_zero_reserve_capacity_rejects_new_candidate(self):
        from cwic.models import University,Department,AcademicUnit,AcademicMembership
        from .recruitment_m12 import apply,review
        university=University.objects.create(code='m09-r32-reserve',name='Synthetic reserve test')
        department=Department.objects.create(code='m09-r32-reserve',name='Synthetic department')
        unit=AcademicUnit.objects.create(university=university,department=department,faculty='Synthetic')
        AcademicMembership.objects.create(user=self.user,unit=unit,level='100',verified=True)
        p=defaults();p['reserve_positions']=0;p['founding_university_ids']=[university.pk]
        self.publish(p)
        application=apply(self.user,'lead','Synthetic application',True)
        review(self.owner,application.pk,'shortlisted',80,'Synthetic screening',False)
        with self.assertRaises(ValueError):review(self.owner,application.pk,'reserve',80,'Synthetic evidence',True)
        application.refresh_from_db();self.assertEqual(application.state,'shortlisted')
    def test_provider_provision_rejects_drifted_projection(self):
        from .provider_recovery_m01 import prospective_plan_amount
        self.publish()
        self.assertEqual(prospective_plan_amount(),70000)
        CampusBusinessSettings.objects.filter(pk=1).update(monthly_price_ngn=1000)
        with self.assertRaises(ValueError):prospective_plan_amount()
