from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0061_academic_sync_r98')]
    operations=[migrations.CreateModel(name='AcademicOfflineGrantR99',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('user',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='+',to=settings.AUTH_USER_MODEL)),
        ('feature',models.CharField(max_length=40)),('operation',models.CharField(max_length=36)),
        ('window_start',models.DateField()),('device_key_id',models.CharField(max_length=64)),
        ('amount',models.PositiveIntegerField()),('certificate',models.TextField(editable=False)),('reported_spent',models.PositiveIntegerField(default=0,editable=False)),
        ('expires_at',models.DateTimeField(db_index=True)),('entitlement_version',models.PositiveBigIntegerField()),('policy_revision',models.PositiveBigIntegerField()),
    ],options={'constraints':[models.UniqueConstraint(fields=['user','feature','window_start','operation'],name='r99_offline_grant_once')]})]
