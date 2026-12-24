from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('accounts', '0017_m01_commercial')]
    operations = [
        migrations.AddField(model_name='subscriptionpayment', name='checkout_resolution', field=models.CharField(max_length=16, choices=[('unresolved', 'Unresolved'), ('retryable', 'Confirmed failed'), ('review', 'Owner review'), ('settled', 'Settled')], default='unresolved', editable=False)),
        migrations.AddField(model_name='subscriptionpayment', name='checkout_checked_at', field=models.DateTimeField(null=True, blank=True, editable=False)),
    ]
