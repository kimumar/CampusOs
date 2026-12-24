"""Native tests: no network, no money movement, no production account."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from .models import StudentUser, CampusBusinessSettings, RewardProgrammeActivationM14
from .business_rules_m09 import defaults
from .business_m09 import publish_owner_configuration, current, publish
from .policy_invalidation_m09_r33 import revision, assert_minimum_current, assert_programme_current
from .scheduled_policy_m09_r31 import apply_due

@override_settings(DEBUG=False,CW_STUDENT_CASH_REFERRALS='disabled',CW_M13_PERSONAL_POLICY_ENABLED=False)
class PolicyInvalidationR33(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser('r33-owner@example.test','Synthetic-R33-Test!')
        self.student=StudentUser.objects.create_user(email='r33-student@example.test',email_verified=True)
        CampusBusinessSettings.current()
    def publish(self,config=None,when=None):
        old,_=current()
        return publish_owner_configuration(self.owner,config or defaults(),'Synthetic R33',old.pk if old else 0,when)
    def test_stable_token_and_actual_projection_drift(self):
        self.publish();token=revision();self.assertEqual(token,revision());self.assertEqual(len(token),64)
        CampusBusinessSettings.objects.filter(pk=1).update(monthly_price_ngn=1000)
        self.assertNotEqual(token,revision())
    def test_due_activation_changes_token_only_when_committed(self):
        self.publish();token=revision();config=defaults();config['minimum_payout_kobo']=123456
        due=timezone.now()+timedelta(minutes=1)
        self.publish(config,due);self.assertEqual(token,revision())
        with patch('django.utils.timezone.now',return_value=due+timedelta(seconds=1)):
            apply_due();self.assertNotEqual(token,revision());assert_minimum_current(123456)
            with self.assertRaises(ValueError):assert_minimum_current(100000)
    def test_public_endpoint_exposes_token_only(self):
        self.publish();response=self.client.get(reverse('cw_browser_policy_revision_m09'))
        self.assertEqual(response.status_code,200);self.assertEqual(set(response.json()),{'revision'})
        self.assertIn('no-store',response['Cache-Control']);self.assertEqual(response.json()['revision'],revision())
    def test_account_endpoint_is_bound_to_authenticated_student(self):
        self.publish();client=APIClient();url=reverse('cw_account_policy_revision_m09')
        self.assertIn(client.get(url).status_code,(401,403));client.force_authenticate(self.student)
        response=client.get(url);self.assertEqual(response.status_code,200)
        self.assertEqual(response.json(),{'revision':revision(),'account_id':str(self.student.pk),'ambassador_designated':False})
        self.assertIn('no-store',response['Cache-Control'])
    def test_event_guard_preserves_historical_programme(self):
        policy=self.publish();at=timezone.now()
        activation=RewardProgrammeActivationM14.objects.create(programme='campus',policy=policy,actor=self.owner,reason='Synthetic',effective_at=at)
        config=defaults();config['campus_share_bps']=800
        # Deliberately publish a planning revision without advancing the activation.
        publish(self.owner,config,'Synthetic drift',policy.pk)
        self.assertEqual(assert_programme_current(activation,'campus',at),activation)
        with self.assertRaises(ValueError):assert_programme_current(activation,'campus')

    @override_settings(CW_PAYOUT_DESTINATION_KEY='synthetic-destination-key-for-tests-only')
    def test_stale_withdrawal_is_rejected_and_exact_replay_is_preserved(self):
        import uuid
        from .withdrawals_m01 import request_withdrawal
        from .models import StudentWithdrawalM01
        self.publish();old=revision()
        config=defaults();config['minimum_payout_kobo']=110000
        self.publish(config);fresh=revision();key=str(uuid.uuid4())
        with patch('accounts.withdrawals_m01.enabled',return_value=True),patch('accounts.withdrawals_m01.wallet',return_value={'available_kobo':150000}):
            with self.assertRaises(ValueError):request_withdrawal(self.student,150000,key,'058','1234567890',policy_revision=old)
            self.assertFalse(StudentWithdrawalM01.objects.filter(referrer=self.student).exists())
            row=request_withdrawal(self.student,150000,key,'058','1234567890',policy_revision=fresh)
            self.assertEqual(row.minimum_kobo_at_request,110000)
            self.assertEqual(request_withdrawal(self.student,150000,key,'058','1234567890',policy_revision=old).pk,row.pk)
