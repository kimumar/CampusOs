"""Staged native tests for SUPPORT01. Synthetic accounts; no provider/model use."""
from django.test import TransactionTestCase,override_settings
from rest_framework.test import APIClient
from unittest.mock import patch
from uuid import uuid4
from accounts.models import StudentUser,SupportTicket,SupportMessageR180
from accounts.support_chat_r180 import start,reply,thread,lifecycle,review_snapshot,publish_reviewed,optional_help
from accounts.supervision_rules_r179 import DEFAULT
from accounts.executive_actions_r176 import preview,execute
from cwic.models import DomainEvent

@override_settings(CWIC_CANDIDATE_ENABLED=True)
class M43ANative(TransactionTestCase):
    def setUp(self):
        self.a=StudentUser.objects.create_user(email='support245a@example.test',password='NativeTest245!',email_verified=True)
        self.b=StudentUser.objects.create_user(email='support245b@example.test',password='NativeTest245!',email_verified=True)
        self.owner=StudentUser.objects.create_superuser(email='support245owner@example.test',password='NativeTest245!')
    def draft(self,ticket):
        p=preview(self.owner,'synthetic-session','support_draft',{'ticket':ticket,'body':'Please review the recorded evidence in your subscription screen.'},'Review this support case')
        execute(self.owner,'synthetic-session',p['token'],confirmed=True,fresh_mfa=lambda:True)
        return DomainEvent.objects.filter(kind='business.commercial_r64.executive_private_draft_r176',payload__type='support_draft').latest('pk').pk
    def test_context_and_private_replay(self):
        k=str(uuid4())
        with patch('accounts.supervision_r179.current',return_value=(1,DEFAULT)),patch('accounts.support_investigation_r181.investigate',return_value={'paid_access':None}) as inv,patch('accounts.support_optional_r187.run') as model:
            p=start(self.a,'feature_help','I paid for Plus but cannot open it.',k)
            self.assertEqual(start(self.a,'feature_help','I paid for Plus but cannot open it.',k)['id'],p['id'])
            inv.assert_called_once_with(self.a,'billing');model.assert_not_called()
        self.assertEqual(p['status'],'human_review_requested');self.assertFalse(p['optional_feature_help']);self.assertIn('unavailable or incomplete',thread(self.a,p['id'])['messages'][1]['body'])
        with self.assertRaises(PermissionError):thread(self.b,p['id'])
        self.assertEqual(SupportTicket.objects.filter(user=self.a).count(),1)
    def test_legacy_submission_and_lifecycle(self):
        client=APIClient();client.force_authenticate(self.a);key=str(uuid4());data={'category':'general','message':'My account was hacked and charged.'}
        for _ in range(2):
            r=client.post('/api/v1/auth/support-tickets/',data,format='json',HTTP_IDEMPOTENCY_KEY=key);self.assertEqual(r.status_code,201);self.assertEqual(r['Cache-Control'],'private, no-store')
        t=SupportTicket.objects.get(user=self.a);self.assertEqual(t.category,'privacy');self.assertIsNotNone(t.escalated_at)
        self.assertTrue(lifecycle(self.a,t.pk,'resolve',str(uuid4()))['resolved']);self.assertFalse(lifecycle(self.a,t.pk,'reopen',str(uuid4()))['resolved'])
        client.force_authenticate(self.b);self.assertEqual(client.get('/api/v1/auth/support-chat/',{'ticket':t.pk}).status_code,403)
    def test_review_changes_and_audit(self):
        p=start(self.a,'feature_help','Where is my weekly report?',str(uuid4()));t=SupportTicket.objects.get(pk=p['id']);draft=self.draft(t.pk);old=review_snapshot(t)
        SupportMessageR180.objects.filter(ticket=t,source='automated').update(body='Updated approved feature guidance.')
        self.assertNotEqual(review_snapshot(t),old)
        with self.assertRaises(ValueError):publish_reviewed(self.owner,t.pk,draft,old)
        draft=self.draft(t.pk);new=review_snapshot(t)
        with self.assertRaises(PermissionError):publish_reviewed(self.b,t.pk,draft,new)
        p=publish_reviewed(self.owner,t.pk,draft,new);self.assertFalse(p['resolved'])
        self.assertEqual(DomainEvent.objects.filter(key='support-reviewed-r245:'+str(draft)).count(),1)
        with self.assertRaises(ValueError):publish_reviewed(self.owner,t.pk,draft,new)
    def test_sensitive_followup_blocks_optional_and_keeps_human(self):
        p=start(self.a,'feature_help','How can I open my timetable?',str(uuid4()));reply(self.a,p['id'],'I was charged twice for access.',str(uuid4()))
        self.assertFalse(thread(self.a,p['id'])['optional_feature_help'])
        with patch('accounts.support_optional_r187.run') as model:
            with self.assertRaises(PermissionError):optional_help(self.a,p['id'],'timetable',str(uuid4()),lambda:True)
            model.assert_not_called()
        self.assertTrue(thread(self.a,p['id'])['human_assistance_available'])
    def test_owner_pre_draft_review_is_read_only(self):
        from django.test import RequestFactory
        from accounts.owner_review_views_r178 import support
        p=start(self.a,'bug','The report page has an error.',str(uuid4()));factory=RequestFactory()
        request=factory.get('/control/support-drafts/%s/0/'%p['id']);request.user=self.b
        with patch('accounts.owner_review_views_r178.fresh',return_value=True):
            self.assertEqual(support(request,p['id'],0).status_code,403)
        request.user=self.owner
        with patch('accounts.owner_review_views_r178.fresh',return_value=True):
            response=support(request,p['id'],0)
        self.assertEqual(response.status_code,200);self.assertIn(b'The report page has an error.',response.content)
        self.assertNotIn(b'Confirm and send reviewed reply',response.content)
        self.assertFalse(SupportMessageR180.objects.filter(ticket_id=p['id'],source='owner').exists())
