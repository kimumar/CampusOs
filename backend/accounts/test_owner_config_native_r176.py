"""Native integration fixtures, run in pinned Django/PostgreSQL acceptance environment."""
from django.test import TransactionTestCase
from accounts.models import StudentUser
from accounts.executive_actions_r176 import preview,execute
from accounts.university_ad_config_r176 import current
from accounts.university_ad_config_rules_r176 import DEFAULT
from cwic.models import DomainEvent

class OwnerConfiguration(TransactionTestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='owner-r176@example.test',password='ExamplePass123!')
        self.student=StudentUser.objects.create_user(email='student-r176@example.test',password='ExamplePass123!')
    def proposal(self):return preview(self.owner,'session-a','university_ad',{**DEFAULT,'base_kobo':800000},'Test reviewed prospective price')
    def test_draft_and_mfa(self):
        before=DomainEvent.objects.count();p=self.proposal();self.assertEqual(before,DomainEvent.objects.count())
        with self.assertRaises(PermissionError):execute(self.owner,'session-a',p['token'],confirmed=True,fresh_mfa=lambda:False)
        self.assertEqual(current()[1],DEFAULT)
    def test_commit_replay_and_session(self):
        p=self.proposal()
        with self.assertRaises(PermissionError):execute(self.owner,'session-b',p['token'],confirmed=True,fresh_mfa=lambda:True)
        r=execute(self.owner,'session-a',p['token'],confirmed=True,fresh_mfa=lambda:True)
        self.assertEqual(r['state'],'committed');self.assertEqual(current()[1]['base_kobo'],800000)
        with self.assertRaises(ValueError):execute(self.owner,'session-a',p['token'],confirmed=True,fresh_mfa=lambda:True)
    def test_non_owner(self):
        with self.assertRaises(PermissionError):preview(self.student,'session-a','university_ad',DEFAULT,'Not authorized')
