from django.conf import settings
from django.db import models

class AcademicRecord(models.Model):
    # Keep the same primary-key type declared in migration 0003. An implicit
    # Django-generated id would differ in migration state and block --check.
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="academic_records")
    kind = models.CharField(max_length=16, choices=[
        ("course", "Course"), ("lecture", "Lecture"),
        ("lesson_note", "Lesson note"), ("recall_session", "Recall session"), ("task", "Academic task metadata"), ("brain_state", "Explicit Academic Brain metadata"),
    ])
    record_id = models.CharField(max_length=100)
    payload = models.JSONField(default=dict)
    modified_at = models.DateTimeField()
    is_deleted = models.BooleanField(default=False)
    server_revision = models.PositiveBigIntegerField(default=0)
    sync_managed = models.BooleanField(default=False)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "kind", "record_id"], name="unique_academic_record_per_user")]
        indexes = [models.Index(fields=["user","server_revision"],name="academic_delta_r98_idx")]

class AcademicSyncClockR98(models.Model):
    """Account-bound monotonic sequence; never reset on ordinary record deletion."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,primary_key=True,related_name='+')
    revision = models.PositiveBigIntegerField(default=0)
