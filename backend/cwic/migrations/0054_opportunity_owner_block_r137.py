from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('cwic','0053_resource_admission_r119')]
    operations=[migrations.AddField(model_name='opportunity',name='owner_blocked_r137',field=models.BooleanField(default=False))]
