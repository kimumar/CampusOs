from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('cwic','0038_opportunity_permission056')]
    operations=[migrations.AddField(model_name='governancerequest',name='appeal_of',field=models.ForeignKey('cwic.governancerequest',null=True,blank=True,on_delete=django.db.models.deletion.PROTECT,related_name='linked_appeals'))]
