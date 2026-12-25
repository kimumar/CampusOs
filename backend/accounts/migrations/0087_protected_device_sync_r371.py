from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0086_grouped_sponsor_r351'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name='ProtectedDeviceSyncR371',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('operation_id', models.CharField(max_length=240)),
                ('record_id', models.CharField(max_length=240)),
                ('action', models.CharField(max_length=8)),
                ('revision', models.PositiveBigIntegerField()),
                ('state', models.CharField(max_length=16)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddConstraint(model_name='protecteddevicesyncr371', constraint=models.UniqueConstraint(fields=('user', 'operation_id'), name='r371_protected_sync_operation_once')),
        migrations.AddConstraint(model_name='protecteddevicesyncr371', constraint=models.CheckConstraint(condition=models.Q(action__in=['upsert', 'delete']), name='r371_protected_sync_action')),
        migrations.AddConstraint(model_name='protecteddevicesyncr371', constraint=models.CheckConstraint(condition=models.Q(state__in=['accepted', 'conflict']), name='r371_protected_sync_state')),
        migrations.AddIndex(model_name='protecteddevicesyncr371', index=models.Index(fields=['user', 'record_id', 'revision'], name='r371_protected_sync_record_idx')),
    ]
