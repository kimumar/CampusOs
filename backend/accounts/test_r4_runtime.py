"""Prepared native Django acceptance; not executed without Django."""
import uuid
from datetime import timedelta
from unittest.mock import patch
from django.db import IntegrityError,transaction
from django.test import TestCase,override_settings
from django.utils import timezone
from cwic.models import University,Department,AcademicUnit,AcademicMembership
from cwic.membership055c import transition as membership_transition
from .models import StudentUser,StudentWithdrawalM01,ReferralPolicyBindingM13
from .business_m09 import publish,appoint,respond
from .business_rules_m09 import defaults
from .ambassador_lifecycle_m12 import transition
from .referral_binding_m13 import register_referral
from .withdrawal_policy_m14 import activate,active_minimum,reservation_minimum
from .withdrawals_m01 import request_withdrawal,wallet

@override_settings(CW_PAYOUT_DESTINATION_KEY='synthetic-destination-key-for-tests-only')
class R4Runtime(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner=StudentUser.objects.create_user(email='r4-owner@example.test',is_staff=True,is_superuser=True,email_verified=True)
        cls.ref=StudentUser.objects.create_user(email='r4-ref@example.test',email_verified=True)
        cls.old=StudentUser.objects.create_user(email='r4-old@example.test',email_verified=True)
        cls.new=StudentUser.objects.create_user(email='r4-new@example.test',email_verified=True)
        uni=University.objects.create(code='r4-u',name='Synthetic');dept=Department.objects.create(code='r4-d',name='Synthetic');cls.unit=AcademicUnit.objects.create(university=uni,department=dept,faculty='Synthetic');cls.member=AcademicMembership.objects.create(user=cls.ref,unit=cls.unit,verified=True,level='100')
        cfg=defaults();cfg['founding_university_ids']=[uni.pk];cfg['minimum_payout_kobo']=50000;cls.policy=publish(cls.owner,cfg,'Synthetic',0)
    def test_prospective_and_membership_suspension(self):
        old=register_referral(self.old,self.ref);self.assertEqual(old.policy_binding_m13.kind,'ordinary')
        a=appoint(self.owner,self.ref.pk,'lead','Synthetic');respond(self.ref,a.pk,a.agreement_digest);transition(self.owner,a.pk,'activate','Synthetic',timezone.now()+timedelta(days=30))
        new=register_referral(self.new,self.ref);self.assertEqual(new.policy_binding_m13.kind,'ambassador');self.assertEqual(new.policy_binding_m13.policy_id,self.policy.pk)
        membership_transition(actor=self.owner,member_id=self.member.pk,unit=self.unit,level='100',verified=False,reason='Synthetic revocation');self.ref.refresh_from_db();a.refresh_from_db();self.assertIsNone(self.ref.ambassador_until);self.assertEqual(a.state,'suspended');self.assertEqual(ReferralPolicyBindingM13.objects.get(attribution=old).kind,'ordinary');self.assertEqual(ReferralPolicyBindingM13.objects.get(attribution=new).kind,'ambassador')
    def test_dynamic_minimum_snapshot(self):
        self.assertEqual(wallet(self.ref)['minimum_payout_kobo'],100000)
        a=activate(self.owner,self.policy.pk,0,'Synthetic minimum');self.assertEqual(wallet(self.ref)['minimum_payout_kobo'],50000)
        with patch('accounts.withdrawals_m01.enabled',return_value=True),patch('accounts.withdrawals_m01.wallet',return_value={'available_kobo':50000}):
            r=request_withdrawal(self.ref,50000,str(uuid.uuid4()),'058','1234567890')
        self.assertEqual(r.minimum_activation_id,a.pk);self.assertEqual(reservation_minimum(r),50000)
        p=defaults();p['minimum_payout_kobo']=150000;v=publish(self.owner,p,'Synthetic increase',self.policy.pk);activate(self.owner,v.pk,a.pk,'Synthetic minimum');self.assertEqual(active_minimum()[1],150000);self.assertEqual(reservation_minimum(r),50000)
    def test_legacy_database_floor(self):
        with self.assertRaises(IntegrityError),transaction.atomic():StudentWithdrawalM01.objects.create(referrer=self.ref,amount_kobo=50000,request_key=uuid.uuid4(),minimum_kobo_at_request=50000)
    def test_activation_owner_and_stale(self):
        with self.assertRaises(PermissionError):activate(self.ref,self.policy.pk,0,'Denied')
        with self.assertRaises(ValueError):activate(self.owner,self.policy.pk,123,'Stale')
