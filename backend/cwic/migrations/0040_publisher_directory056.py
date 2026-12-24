from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies=[('cwic','0039_governance_appeal056')]
    operations=[migrations.CreateModel(name='CareerPublisherDirectory056',fields=[
        ('key',models.CharField(max_length=64,primary_key=True,serialize=False)),
        ('url',models.URLField(max_length=2048)),('declarations',models.JSONField(default=list)),
        ('attempted_at',models.DateTimeField(null=True,blank=True)),('checked_at',models.DateTimeField(null=True,blank=True)),
        ('valid_until',models.DateTimeField(null=True,blank=True)),('publisher_count',models.PositiveSmallIntegerField(default=0)),
        ('rejected_count',models.PositiveSmallIntegerField(default=0)),('last_error',models.CharField(max_length=100,blank=True)),
        ('probe_token',models.CharField(max_length=32,blank=True)),('lease_until',models.DateTimeField(null=True,blank=True)),
    ])]
