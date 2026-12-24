from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('accounts', '0076_m50c_core_storage_bound')]
    operations = [
        migrations.RemoveConstraint(model_name='settledpaymentevidencem13', name='m13_known_provider'),
        migrations.AddConstraint(model_name='settledpaymentevidencem13', constraint=models.CheckConstraint(condition=models.Q(provider__in=['paystack','google','opay']), name='m13_known_provider')),
        migrations.AlterField(model_name='rewardevidencecaptureattemptm13', name='provider', field=models.CharField(max_length=12, choices=[('paystack','Paystack'),('google','Google Play'),('opay','OPay')])),
    ]
