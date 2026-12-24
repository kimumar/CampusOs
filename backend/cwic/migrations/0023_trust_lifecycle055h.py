from django.db import migrations,models
class Migration(migrations.Migration):
    dependencies=[('cwic','0022_security_incidents055g')]
    operations=[
        migrations.AddField(model_name='trialkeycontinuity',name='retired_fingerprints',field=models.JSONField(default=list)),
        migrations.CreateModel(name='TrialRetirementProof',fields=[('digest',models.CharField(max_length=64,primary_key=True,serialize=False)),('successor',models.CharField(max_length=64))]),
        migrations.CreateModel(name='DeviceKeyLifecycle',fields=[('key_id',models.CharField(max_length=64,primary_key=True,serialize=False)),('retired_at',models.DateTimeField(null=True,blank=True))]),
    ]
