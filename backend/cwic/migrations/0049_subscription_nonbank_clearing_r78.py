from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('cwic','0048_commercial_event_time_r75')]
    operations=[
        migrations.AlterField(model_name='banksettlement',name='bank_reference',field=models.CharField(max_length=120,unique=True,null=True,blank=True)),
        migrations.AddField(model_name='banksettlement',name='provider_clearing_batch',field=models.OneToOneField(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,related_name='subscription_zero_clearing_r78',to='cwic.domainevent')),
        migrations.AddConstraint(model_name='banksettlement',constraint=models.CheckConstraint(condition=(models.Q(provider_clearing_batch__isnull=True,bank_reference__isnull=False)|models.Q(provider_clearing_batch__isnull=False,bank_reference__isnull=True,commercial_batch_movement__isnull=True)),name='cwic_settlement_source_xor_r78')),
    ]
