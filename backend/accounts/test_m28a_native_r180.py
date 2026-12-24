from django.test import TransactionTestCase,override_settings
from accounts.models import StudentUser,SupportTicket
from accounts.support_chat_r180 import start,reply,thread,escalate
from uuid import uuid4
from unittest.mock import patch
from accounts.supervision_rules_r179 import DEFAULT

@override_settings(CWIC_CANDIDATE_ENABLED=True)
class SupportChatNative(TransactionTestCase):
    def setUp(self):
        self.a=StudentUser.objects.create_user(email='supporta180@example.test',password='NativeTest180!',email_verified=True)
        self.b=StudentUser.objects.create_user(email='supportb180@example.test',password='NativeTest180!',email_verified=True)
    def test_private_and_idempotent(self):
        key=str(uuid4());p=start(self.a,'bug','The screen is showing an error',key)
        self.assertEqual(start(self.a,'bug','The screen is showing an error',key)['id'],p['id'])
        with self.assertRaises(PermissionError):thread(self.b,p['id'])
        with self.assertRaises(PermissionError):escalate(self.b,p['id'])
        self.assertEqual(SupportTicket.objects.filter(user=self.a).count(),1)
    def test_escalation_even_when_automation_disabled(self):
        with patch('accounts.supervision_r179.current',return_value=(1,{**DEFAULT,'automated_help':False})):
            p=start(self.a,'feature_help','How do I use this feature?',str(uuid4()))
        self.assertIsNotNone(p['escalated_at']);self.assertFalse(p['resolved'])
        key=str(uuid4());reply(self.a,p['id'],'I still need help with this',key);reply(self.a,p['id'],'I still need help with this',key)
        self.assertEqual(len(thread(self.a,p['id'])['messages']),2)
    def test_r187_lifecycle_and_optional_fallback(self):
        from accounts.support_chat_r180 import lifecycle,optional_help
        from accounts.support_optional_r187 import FALLBACK
        p=start(self.a,'feature_help','Where can I review my study report?',str(uuid4()))
        key=str(uuid4());optional_help(self.a,p['id'],'report',key,lambda:True);r=thread(self.a,p['id'])
        self.assertTrue(any(m['body']==FALLBACK for m in r['messages']))
        optional_help(self.a,p['id'],'report',key,lambda:True);self.assertEqual(len(thread(self.a,p['id'])['messages']),len(r['messages']))
        with self.assertRaises(ValueError):optional_help(self.a,p['id'],'notes',key,lambda:True)
        with self.assertRaises(PermissionError):optional_help(self.b,p['id'],'report',str(uuid4()),lambda:True)
        resolved=lifecycle(self.a,p['id'],'resolve',str(uuid4()));self.assertTrue(resolved['resolved'])
        with self.assertRaises(PermissionError):optional_help(self.a,p['id'],'report',str(uuid4()),lambda:True)
        self.assertFalse(lifecycle(self.a,p['id'],'reopen',str(uuid4()))['resolved'])

    def test_optional_help_obeys_owner_switch_and_preserves_human_review(self):
        from accounts.support_chat_r180 import optional_help
        from accounts.support_optional_r187 import FALLBACK
        p=start(self.a,'feature_help','Where is my timetable?',str(uuid4()))
        with patch('accounts.supervision_r179.current',return_value=(1,{**DEFAULT,'automated_help':False})),patch('accounts.support_optional_r187.run') as model:
            optional_help(self.a,p['id'],'timetable',str(uuid4()),lambda:True)
            model.assert_not_called()
        r=thread(self.a,p['id'])
        self.assertTrue(any(m['body']==FALLBACK for m in r['messages']))
        self.assertTrue(escalate(self.a,p['id'])['human_assistance_available'])
