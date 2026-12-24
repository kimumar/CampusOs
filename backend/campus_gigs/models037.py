from django.db import models

class SourceEvidence037(models.Model):
    source=models.OneToOneField('campus_gigs.JobSource',on_delete=models.CASCADE,related_name='evidence037')
    status=models.CharField(max_length=24,default='discovered',db_index=True)
    official_employer_url=models.URLField(max_length=800,blank=True)
    permission_url=models.URLField(max_length=800,blank=True)
    permission_note=models.TextField(blank=True)
    permission_expires=models.DateTimeField(null=True,blank=True)
    last_probe=models.DateTimeField(null=True,blank=True,db_index=True)
    raw_count=models.PositiveIntegerField(default=0)
    qualified_count=models.PositiveIntegerField(default=0)
    last_error=models.CharField(max_length=240,blank=True)
    details=models.JSONField(default=dict,blank=True)
    class Meta: app_label='campus_gigs'
