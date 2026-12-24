import django.db.models.deletion
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('campus_gigs','0004_verification_saved036')]
    operations=[migrations.CreateModel(name='SourceEvidence037',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('status',models.CharField(db_index=True,default='discovered',max_length=24)),
        ('official_employer_url',models.URLField(blank=True,max_length=800)),
        ('permission_url',models.URLField(blank=True,max_length=800)),
        ('permission_note',models.TextField(blank=True)),
        ('permission_expires',models.DateTimeField(blank=True,null=True)),
        ('last_probe',models.DateTimeField(blank=True,db_index=True,null=True)),
        ('raw_count',models.PositiveIntegerField(default=0)),('qualified_count',models.PositiveIntegerField(default=0)),
        ('last_error',models.CharField(blank=True,max_length=240)),('details',models.JSONField(blank=True,default=dict)),
        ('source',models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,related_name='evidence037',to='campus_gigs.jobsource')),
    ])]
