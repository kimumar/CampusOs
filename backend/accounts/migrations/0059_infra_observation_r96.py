from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('accounts','0058_auth_throttle_r95')]
    operations = [
        migrations.AddField(model_name="studentprofile",name="managed_r96",field=models.BooleanField(default=False)),
        migrations.CreateModel(name='InfrastructureObservationR96', fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('month',models.DateField(db_index=True)),('observed_at',models.DateTimeField(db_index=True)),
            ('actual_kobo',models.PositiveBigIntegerField()),('committed_kobo',models.PositiveBigIntegerField()),
            ('reserved_kobo',models.PositiveBigIntegerField()),('projected_kobo',models.PositiveBigIntegerField()),
            ('evidence',models.CharField(max_length=240)),('created_at',models.DateTimeField(auto_now_add=True)),
            ('owner',models.ForeignKey(null=True,on_delete=django.db.models.deletion.SET_NULL,related_name='+',to=settings.AUTH_USER_MODEL)),
        ],options={'indexes':[models.Index(fields=['month','-observed_at','-id'],name='r96_infra_latest_idx')]}),
        migrations.CreateModel(name='ProviderObservationR96', fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('observed_at',models.DateTimeField()),('remaining_credits',models.PositiveIntegerField()),
            ('local_consumed',models.PositiveIntegerField()),('effective_limit',models.PositiveIntegerField()),
            ('hard_cap_confirmed',models.BooleanField(default=False)),('evidence',models.CharField(max_length=240)),
            ('created_at',models.DateTimeField(auto_now_add=True)),
            ('allowance',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='observations_r96',to='accounts.providercreditmonthr94')),
            ('owner',models.ForeignKey(null=True,on_delete=django.db.models.deletion.SET_NULL,related_name='+',to=settings.AUTH_USER_MODEL)),
        ],options={'indexes':[models.Index(fields=['allowance','-observed_at','-id'],name='r96_provider_latest_idx')]}),
    ]
