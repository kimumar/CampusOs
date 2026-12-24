from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone

class Migration(migrations.Migration):
    dependencies=[('cwic','0036_operational_event_day056'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name='AutopilotCycle056',fields=[('id',models.PositiveSmallIntegerField(primary_key=True,default=1,editable=False,serialize=False)),('token',models.CharField(max_length=32)),('started_at',models.DateTimeField()),('finished_at',models.DateTimeField(null=True,blank=True))]),
        migrations.CreateModel(name='TaskRecovery056',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('task',models.CharField(max_length=60,unique=True)),('observed_at',models.DateTimeField()),('diagnosis',models.CharField(max_length=40)),('verified_at',models.DateTimeField(null=True,blank=True)),('success_at',models.DateTimeField(null=True,blank=True))]),
        migrations.CreateModel(name='ReplayApproval056',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('approved_at',models.DateTimeField(default=django.utils.timezone.now)),('verified_at',models.DateTimeField(null=True,blank=True)),('receipt',models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,to='cwic.eventdelivery056')),('approved_by',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL))]),
    ]
