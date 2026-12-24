from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('accounts', '0066_browser_security_epoch_r113')]
    # Prospective field defaults only. Never change existing reservations,
    # provider-confirmed agreements, payments or historical accounting evidence.
    operations = [
        migrations.AlterField(model_name='commercerenewalm01', name='plan_amount_kobo', field=models.PositiveBigIntegerField(default=70000, editable=False)),
        migrations.AlterField(model_name='googlepurchasereservationm01', name='monthly_price_kobo', field=models.PositiveBigIntegerField(default=70000)),
    ]
