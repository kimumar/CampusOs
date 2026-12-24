from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('accounts','0050_legacy_mobile_session_r57')]
    operations = [
        migrations.CreateModel(name='AcademicQuotaPolicyM24',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('configuration',models.JSONField()),('reason',models.CharField(max_length=240)),('created_at',models.DateTimeField(auto_now_add=True)),
            ('actor',models.ForeignKey(null=True,on_delete=django.db.models.deletion.SET_NULL,related_name='+',to=settings.AUTH_USER_MODEL))]),
        migrations.CreateModel(name='AcademicUsageM24',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('feature',models.CharField(max_length=40)),('window_start',models.DateField()),('operation',models.CharField(max_length=64)),
            ('amount',models.PositiveIntegerField()),('created_at',models.DateTimeField(auto_now_add=True)),
            ('user',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='academic_usage_m24',to=settings.AUTH_USER_MODEL))],
            options={'constraints':[models.UniqueConstraint(fields=['user','feature','operation'],name='m24_usage_operation_once')], 'indexes':[models.Index(fields=['user','feature','window_start'],name='m24_usage_window_idx')]}),
    ]
