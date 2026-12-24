from django.db import transaction
from django.test import TransactionTestCase
from django.utils import timezone
from accounts.models import StudentUser,AcademicRecord,AcademicSyncClockR98
from accounts.academic_sync_r98 import lock_clock,next_revision,snapshot

class MetadataRestoreR104(TransactionTestCase):
    def test_restored_clock_cannot_reuse_live_revision(self):
        user=StudentUser.objects.create_user('r104-sync@example.test',email_verified=True)
        row=AcademicRecord.objects.create(user=user,kind='course',record_id='a',payload={'id':'a'},modified_at=timezone.now(),server_revision=100)
        AcademicSyncClockR98.objects.create(user=user,revision=2)
        with transaction.atomic():
            owner=StudentUser.objects.select_for_update().get(pk=user.pk)
            self.assertGreater(next_revision(lock_clock(owner)),100)
        self.assertTrue(snapshot(row)['review_required'])
    def test_nonobject_history_is_review_not_payload(self):
        user=StudentUser.objects.create_user('r104-corrupt@example.test',email_verified=True)
        row=AcademicRecord.objects.create(user=user,kind='course',record_id='a',payload=['private'],modified_at=timezone.now(),server_revision=1)
        self.assertEqual(snapshot(row),{'kind':'course','id':'a','revision':1,'review_required':True})
