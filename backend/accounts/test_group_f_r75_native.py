"""Disposable native tests, no real commercial activation or provider calls."""
from django.test import TestCase,override_settings
from django.utils import timezone
from cwic.models import DomainEvent,PolicyDocument,PolicyAcceptance
from .models import StudentUser
from .group_f_r75 import activation_ready,privacy_ready
from .campaigns_r64 import rows,PREFIX,set_category

class GroupF75Native(TestCase):
    @override_settings(DEBUG=False,CW_GROUP_F_RELEASE_ACCEPTED=True,CWIC_CANDIDATE_ENABLED=True,CW_OWNER_MFA_REQUIRED=True,CW_TRUST_REQUIRED=True,CW_REQUEST_PROOF_REQUIRED=True,CW_M15_COMMERCIAL_POSTING_ENABLED=True,CW_GROUP_F_RECEIPT_PATH='',CW_GROUP_F_MANIFEST_PATH='',CW_GROUP_F_RECEIPT_SHA256='')
    def test_flags_without_exact_receipt_fail_closed(self):
        self.assertFalse(activation_ready())
        actor=StudentUser.objects.create_superuser(email='r75-owner@example.invalid')
        with self.assertRaises(ValueError):set_category(actor,'event',0,True)
    def test_current_revision_and_partner_isolation(self):
        for i,identity,partner in [(1,'a','1'),(2,'b','1'),(3,'a','2')]:DomainEvent.objects.create(key=f'r75-{i}',kind=PREFIX+'campaign',payload={'identity':identity,'partner':partner})
        self.assertEqual([r.payload['identity'] for r in rows('campaign',partner_id='1')],['b'])
        self.assertEqual([r.payload['identity'] for r in rows('campaign',limit=1)],['a'])
    def test_latest_privacy_acknowledgement(self):
        user=StudentUser.objects.create_user(email='r75-user@example.invalid',email_verified=True)
        for key in ('terms','privacy'):
            doc=PolicyDocument.objects.create(key=key,version=999,title='Synthetic document',body='Synthetic',published_at=timezone.now());PolicyAcceptance.objects.create(user=user,document=doc)
        self.assertTrue(privacy_ready(user))
        PolicyDocument.objects.create(key='privacy',version=1000,title='Revised synthetic privacy',body='Synthetic',published_at=timezone.now())
        self.assertFalse(privacy_ready(user))
