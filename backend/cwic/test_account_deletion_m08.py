from django.contrib.auth import get_user_model
from django.test import TestCase,override_settings
from django.utils import timezone
from accounts.models import StudentProfile,SubscriptionPayment
from .models import GovernanceRequest,DomainEvent
from .account_deletion_m08 import erase_reviewed_private_account

@override_settings(CW_TRUST_ENABLED=False,CW_PRIVATE_ERASURE_REVIEWED=True)
class AccountDeletionM08(TestCase):
    def setUp(self):
        U=get_user_model();self.owner=U.objects.create_superuser(email='owner-delete@example.test',password='synthetic');self.user=U.objects.create_user(email='private-delete@example.test',email_verified=True)
        self.request=GovernanceRequest.objects.create(user=self.user,kind='account_deletion',detail='synthetic review')
    def erase(self,actor=None):return erase_reviewed_private_account(actor or self.owner,self.request.pk,str(self.user.pk),ownership_verified=True,retention_reviewed=True)
    def test_private_records_erased_and_audit(self):
        StudentProfile.objects.update_or_create(user=self.user,defaults={'preferred_name':'fixture'});self.erase()
        self.assertFalse(get_user_model().objects.filter(pk=self.user.pk).exists());self.assertFalse(GovernanceRequest.objects.filter(pk=self.request.pk).exists());self.assertTrue(DomainEvent.objects.filter(key=f'governance:private-erasure:{self.request.pk}').exists())
    def test_money_preserved(self):
        SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference='delete-fixture',amount_ngn=1000,verified=True,verified_at=timezone.now())
        with self.assertRaises(ValueError):self.erase()
        self.assertTrue(GovernanceRequest.objects.filter(pk=self.request.pk).exists());self.assertTrue(SubscriptionPayment.objects.filter(user=self.user).exists())
    def test_non_owner_refused(self):
        with self.assertRaises(PermissionError):self.erase(self.user)
    def test_other_request_preserved(self):
        GovernanceRequest.objects.create(user=self.user,kind='data_access',detail='fixture')
        with self.assertRaises(ValueError):self.erase()

    def test_retention_inventory_classifies_finance_without_values(self):
        from .retention_inventory_m08 import inventory
        StudentProfile.objects.update_or_create(user=self.user,defaults={'preferred_name':'fixture'})
        SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference='delete-inventory-fixture',amount_ngn=1000,verified=True,verified_at=timezone.now())
        report=inventory(self.user)
        groups={r['model']:r['classification'] for r in report['relations']}
        self.assertEqual(groups['accounts.studentprofile'],'private_candidate')
        self.assertEqual(groups['accounts.subscriptionpayment'],'retention_or_shared_review')
        self.assertFalse(report['complete_erasure_authorized'])
        self.assertNotIn('delete-inventory-fixture',str(report))

    def test_external_identity_is_reported_without_subject_or_deletion(self):
        from .models import ExternalIdentity
        from .retention_inventory_m08 import inventory
        identity=ExternalIdentity.objects.create(user=self.user,provider='google',subject='private-fixture-subject')
        report=inventory(self.user)
        self.assertEqual(report['external_identity_links'],1)
        self.assertNotIn(identity.subject,str(report))
        with self.assertRaises(ValueError):self.erase()
        self.assertTrue(ExternalIdentity.objects.filter(pk=identity.pk).exists())

    def test_restrict_pending_preserves_finance_and_request(self):
        from .account_deletion_m08 import restrict_pending_deletion
        payment=SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference='restrict-fixture',amount_ngn=1000,verified=True,verified_at=timezone.now())
        for _ in range(2):
            self.assertTrue(restrict_pending_deletion(self.owner,self.request.pk,str(self.user.pk),ownership_verified=True))
        self.user.refresh_from_db();self.request.refresh_from_db()
        self.assertFalse(self.user.is_active);self.assertFalse(self.user.has_usable_password())
        self.assertEqual(self.request.status,'pending');self.assertTrue(SubscriptionPayment.objects.filter(pk=payment.pk).exists())

    def test_restore_guard_detects_reactivated_restricted_account(self):
        import tempfile,json
        from pathlib import Path
        from django.core.management import call_command
        from django.core.management.base import CommandError
        from .account_deletion_m08 import restrict_pending_deletion
        restrict_pending_deletion(self.owner,self.request.pk,str(self.user.pk),ownership_verified=True)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'ledger.json'
            call_command('cw_deletion_restore_guard_m08','export',str(path))
            self.assertIn(str(self.user.pk),json.loads(path.read_text())['restricted_accounts'])
            call_command('cw_deletion_restore_guard_m08','check',str(path))
            get_user_model().objects.filter(pk=self.user.pk).update(is_active=True)
            with self.assertRaises(CommandError):call_command('cw_deletion_restore_guard_m08','check',str(path))

    def test_replay_restricts_restored_account_without_removing_finance(self):
        import tempfile,json,hashlib
        from pathlib import Path
        from django.core.management import call_command
        from django.core.management.base import CommandError
        from .models import TrustedDevice,TrustedSession,PushEndpoint,DeviceRecovery
        from datetime import timedelta
        self.user.set_password('Restored-Fixture-Password!123');self.user.save(update_fields=['password'])
        now=timezone.now()
        # An old backup may contain usable credentials and a paid receipt.
        payment=SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference='restore-replay-fixture',amount_ngn=700,verified=True,verified_at=now)
        device=TrustedDevice.objects.create(user=self.user,key_id='a'*64,public_key='fixture')
        session=TrustedSession.objects.create(user=self.user,device=device,refresh_digest='b'*64,password_marker='c'*64,expires_at=now+timedelta(days=1))
        endpoint=PushEndpoint.objects.create(session=session,token='fixture-fid')
        DeviceRecovery.objects.create(user=self.user,key_id='a'*64,digest='d'*64,password_marker='c'*64,expires_at=now+timedelta(minutes=10),issued_at=now)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'ledger.json';p.write_text(json.dumps({'schema':2,'accounts':[],'restricted_accounts':[str(self.user.pk)],'unmapped_historical_events':0}));digest=hashlib.sha256(p.read_bytes()).hexdigest()
            with self.assertRaises(CommandError):call_command('cw_deletion_restore_guard_m08','replay',str(p),expected_sha256=digest)
            with self.assertRaises(CommandError):call_command('cw_deletion_restore_guard_m08','replay',str(p),expected_sha256='0'*64,offline_restore_target=True)
            for _ in range(2):call_command('cw_deletion_restore_guard_m08','replay',str(p),expected_sha256=digest,offline_restore_target=True)
            call_command('cw_deletion_restore_guard_m08','check',str(p),expected_sha256=digest)
            self.user.refresh_from_db();device.refresh_from_db();session.refresh_from_db();endpoint.refresh_from_db()
            self.assertFalse(self.user.is_active);self.assertFalse(self.user.has_usable_password())
            self.assertIsNotNone(device.revoked_at);self.assertIsNotNone(session.revoked_at);self.assertFalse(endpoint.active)
            self.assertFalse(DeviceRecovery.objects.filter(user=self.user).exists());self.assertTrue(SubscriptionPayment.objects.filter(pk=payment.pk).exists())
            # An independently exported ledger must retain replayed dispositions.
            out=Path(d)/'new.json';call_command('cw_deletion_restore_guard_m08','export',str(out));self.assertIn(str(self.user.pk),json.loads(out.read_text())['restricted_accounts'])

    def test_erased_account_restoration_remains_blocked_after_local_suppression(self):
        import tempfile,json,hashlib
        from pathlib import Path
        from django.core.management import call_command
        from django.core.management.base import CommandError
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'ledger.json';p.write_text(json.dumps({'schema':2,'accounts':[str(self.user.pk)],'restricted_accounts':[],'unmapped_historical_events':0}));digest=hashlib.sha256(p.read_bytes()).hexdigest()
            with self.assertRaises(CommandError):call_command('cw_deletion_restore_guard_m08','replay',str(p),expected_sha256=digest,offline_restore_target=True)
            self.user.refresh_from_db();self.assertFalse(self.user.is_active);self.assertFalse(self.user.has_usable_password())
            self.assertTrue(GovernanceRequest.objects.filter(pk=self.request.pk).exists())
