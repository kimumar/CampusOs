from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('cwic','0059_trusted_rotation_recovery_r204')]
    operations=[migrations.AddField(model_name='resourceadmissionr119',name='inference_meta',field=models.JSONField(default=dict,blank=True))]
