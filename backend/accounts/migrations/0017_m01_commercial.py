from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('accounts', '0016_renewal_attempt056')]
    operations = [
        migrations.AddField(model_name='campusbusinesssettings', name='monthly_intro_price_ngn', field=models.PositiveIntegerField(default=300)),
        migrations.AddField(model_name='subscriptionpayment', name='pricing_basis', field=models.CharField(max_length=12, choices=[('legacy', 'Legacy recorded price'), ('intro', 'First paid month'), ('standard', 'Standard monthly')], default='legacy', editable=False)),
        migrations.AlterField(model_name='campusbusinesssettings', name='quarterly_sales_enabled', field=models.BooleanField(default=False)),
    ]
