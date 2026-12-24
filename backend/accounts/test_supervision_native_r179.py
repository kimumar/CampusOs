from datetime import timedelta
from django.test import TransactionTestCase,override_settings
from django.utils import timezone
from accounts.models import StudentUser,SupportTicket
from accounts.supervision_r179 import support_metrics,review_queue,current
from accounts.supervision_rules_r179 import DEFAULT
from accounts.executive_actions_r176 import preview,execute
from accounts.executive_read_r175 import investigate
from unittest.mock import patch

@override_settings(CWIC_CANDIDATE_ENABLED=True,CW_OWNER_MFA_REQUIRED=False)
class SupervisionNative(TransactionTestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='owner179@example.test',password='NativeTest179!')
        self.student=StudentUser.objects.create_user(email='student179@example.test',password='NativeTest179!',email_verified=True)
    def test_ticket_aggregate_and_queue_isolation(self):
        for _ in range(6):SupportTicket.objects.create(user=self.student,category='payment',message='private native fixture')
        d=support_metrics(timezone.now(),7);self.assertEqual(d['tickets'],6);self.assertEqual(d['categories'],[]);self.assertIsNone(d['human_escalations']);self.assertNotIn('private native fixture',str(d))
        self.assertEqual(len(review_queue(self.owner)),6)
        with self.assertRaises(PermissionError):review_queue(self.student)
        with self.assertRaises(PermissionError):investigate(self.student,{'tool':'support'})
    def test_config_replay(self):
        p=preview(self.owner,'session','support_policy',{**DEFAULT,'reminder_hours':72},'Reviewed support settings')
        execute(self.owner,'session',p['token'],confirmed=True,fresh_mfa=lambda:True)
        self.assertEqual(current()[1]['reminder_hours'],72)
        with self.assertRaises(ValueError):execute(self.owner,'session',p['token'],confirmed=True,fresh_mfa=lambda:True)
    def test_briefing_cadence(self):
        from accounts.supervision_r179 import build_briefing
        now=timezone.now()
        with patch('accounts.supervision_r179.safe_report',return_value={'data':{},'state':'recorded','limitations':[],'observed_at':now.isoformat()}) as read,patch('accounts.supervision_r179.exceptional',return_value={}):
            first=build_briefing(now);self.assertEqual(read.call_count,15)
            with patch('accounts.supervision_r179.latest_supervision',return_value=first):
                read.reset_mock();build_briefing(now);self.assertEqual(read.call_count,0)
