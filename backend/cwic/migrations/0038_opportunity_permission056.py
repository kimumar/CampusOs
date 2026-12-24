from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('cwic','0037_recovery056')]
    operations=[migrations.AddField(model_name='opportunityevidence',name='verified_permission_digest',field=models.CharField(max_length=64,blank=True,default=''))]
