from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('accounts','0059_infra_observation_r96')]
    operations = [
        migrations.CreateModel(name='InfrastructureGateR97',fields=[
            ('id',models.PositiveSmallIntegerField(default=1,editable=False,primary_key=True,serialize=False)),
            ('version',models.PositiveBigIntegerField(default=0))]),
        migrations.CreateModel(name='InfrastructureReservationR97',fields=[
            ('key',models.CharField(max_length=80,primary_key=True,serialize=False)),('month',models.DateField(db_index=True)),
            ('amount_kobo',models.PositiveBigIntegerField()),('purpose',models.CharField(max_length=120)),('evidence',models.CharField(max_length=240)),
            ('created_at',models.DateTimeField(auto_now_add=True)),('state',models.CharField(default='pending',max_length=12)),
            ('settled_kobo',models.PositiveBigIntegerField(null=True)),('settlement_evidence',models.CharField(blank=True,max_length=240)),
            ('settled_at',models.DateTimeField(null=True)),
            ('owner',models.ForeignKey(null=True,on_delete=django.db.models.deletion.SET_NULL,related_name='+',to=settings.AUTH_USER_MODEL)),
            ('settled_by',models.ForeignKey(null=True,on_delete=django.db.models.deletion.SET_NULL,related_name='+',to=settings.AUTH_USER_MODEL)),
        ],options={'indexes':[models.Index(fields=['state','month'],name='r97_infra_state_month_idx')],
            'constraints':[models.CheckConstraint(condition=models.Q(amount_kobo__gt=0),name='r97_infra_positive'),
                models.CheckConstraint(condition=models.Q(state='pending',settled_kobo__isnull=True,settled_at__isnull=True)|models.Q(state='settled',settled_kobo__isnull=False,settled_at__isnull=False),name='r97_infra_state_valid')]}),
    ]
