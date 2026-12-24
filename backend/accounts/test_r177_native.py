"""Native transaction checks; no live provider or scheduler side effects."""
from django.test import TransactionTestCase
from accounts.models import StudentUser
from accounts.executive_actions_r176 import preview,execute
from accounts.ai_transition_rules_r177 import DEFAULT
from accounts.ai_transition_r177 import current
from accounts.staff_lifecycle_r177 import invitation,respond
from cwic.models import DomainEvent

class R177Native(TransactionTestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='owner-r177@example.test',password='ExamplePass123!')
        self.student=StudentUser.objects.create_user(email='student-r177@example.test',password='ExamplePass123!')
        self.student.email_verified=True;self.student.save(update_fields=['email_verified'])
    def commit(self,name,args):
        p=preview(self.owner,'s',name,args,'Reviewed native test proposal')
        return execute(self.owner,'s',p['token'],confirmed=True,fresh_mfa=lambda:True)
    def test_policy_and_receipt(self):
        self.assertEqual(self.commit('ai_transition',{**DEFAULT,'normal_tokens':256})['state'],'committed')
        self.assertEqual(current()[1]['normal_tokens'],256)
        self.assertFalse(current()[1]['generation_enabled'])
    def test_rejected_receipt(self):
        p=preview(self.owner,'s','ai_transition',DEFAULT,'Reviewed native test proposal')
        with self.assertRaises(PermissionError):execute(self.owner,'other',p['token'],confirmed=True,fresh_mfa=lambda:True)
        self.assertTrue(DomainEvent.objects.filter(kind='business.executive_rejected_r177').exists())
    def test_staff_dormant_invitation(self):
        from django.utils import timezone
        from datetime import timedelta
        args={'user_id':str(self.student.pk),'bundles':['career'],'capabilities':[],'institution_ids':[],'expires_at':(timezone.now()+timedelta(days=7)).isoformat(),'operation':'invite'}
        self.commit('staff',args);r=invitation(self.student);self.assertIsNotNone(r)
        respond(self.student,r.pk,True)
        self.commit('staff',{**args,'operation':'assign'})
        self.student.refresh_from_db();self.assertFalse(self.student.is_staff);self.assertFalse(self.student.is_superuser)
