from django.conf import settings
from django.db import models
from django.utils import timezone

class JobVerification036(models.Model):
    job = models.OneToOneField('campus_gigs.JobOpportunity', on_delete=models.CASCADE, related_name='verification036')
    canonical_hash = models.CharField(max_length=64, unique=True)
    fingerprint = models.CharField(max_length=64, db_index=True)
    observed_at = models.DateTimeField(default=timezone.now, db_index=True)
    first_seen = models.DateTimeField(default=timezone.now)
    evidence = models.JSONField(default=dict)
    class Meta:
        app_label='campus_gigs'

class SavedJob036(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    job = models.ForeignKey('campus_gigs.JobOpportunity',on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='campus_gigs'
        constraints=[models.UniqueConstraint(fields=['user','job'],name='gigs036_saved_unique')]
