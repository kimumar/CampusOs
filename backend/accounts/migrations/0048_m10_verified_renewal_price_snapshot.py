from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('accounts', '0047_m10_google_price_reservations')]
    operations = [
        migrations.AddField(
            model_name='commercerenewalm01',
            name='plan_amount_verified',
            field=models.BooleanField(default=False, editable=False),
        ),
    ]
