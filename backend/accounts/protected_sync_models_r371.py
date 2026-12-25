from django.conf import settings
from django.db import models


class ProtectedDeviceSyncR371(models.Model):
    """Account-scoped metadata receipts. No private record content is stored."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    operation_id = models.CharField(max_length=240)
    record_id = models.CharField(max_length=240)
    action = models.CharField(max_length=8)
    revision = models.PositiveBigIntegerField()
    state = models.CharField(max_length=16)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'operation_id'], name='r371_protected_sync_operation_once'),
            models.CheckConstraint(condition=models.Q(action__in=['upsert', 'delete']), name='r371_protected_sync_action'),
            models.CheckConstraint(condition=models.Q(state__in=['accepted', 'conflict']), name='r371_protected_sync_state'),
        ]
        indexes = [models.Index(fields=['user', 'record_id', 'revision'], name='r371_protected_sync_record_idx')]
