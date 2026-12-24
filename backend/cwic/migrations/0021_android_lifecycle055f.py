from django.db import migrations,models
class Migration(migrations.Migration):
    dependencies=[('cwic','0020_apple_risk055f')]
    operations=[migrations.AddField(model_name='androidkeyattestation',name='enrollment_nonce',field=models.CharField(blank=True,max_length=43)),migrations.AddField(model_name='androidkeyattestation',name='policy_digest',field=models.CharField(blank=True,max_length=64))]
