from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('cwic','0046_host_supervision_fencing_m17')]
    operations = [migrations.AddField(model_name='banksettlement',name='commercial_batch_movement',field=models.OneToOneField(null=True,blank=True,on_delete=django.db.models.deletion.PROTECT,related_name='subscription_batch_r72',to='cwic.bankmovement055m'))]
