from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('accounts','0056_m15_nonbank_receipt_r87')]
    operations = [
        migrations.CreateModel(name='ProviderCreditMonthR94', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('provider', models.CharField(max_length=24)), ('month', models.DateField()),
            ('daily_limit', models.PositiveIntegerField()), ('monthly_limit', models.PositiveIntegerField()),
            ('consumed', models.PositiveIntegerField(default=0)), ('enabled', models.BooleanField(default=False)),
            ('zero_charge', models.BooleanField(default=False)), ('evidence', models.CharField(max_length=240)),
            ('created_at', models.DateTimeField(auto_now_add=True)),
            ('approved_by', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
        ], options={'constraints':[models.UniqueConstraint(fields=('provider','month'),name='r94_provider_month_once')]}),
        migrations.CreateModel(name='ProviderCreditDayR94', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('day', models.DateField()), ('consumed', models.PositiveIntegerField(default=0)),
            ('month', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='days',to='accounts.providercreditmonthr94')),
        ], options={'constraints':[models.UniqueConstraint(fields=('month','day'),name='r94_provider_day_once')]}),
    ]
