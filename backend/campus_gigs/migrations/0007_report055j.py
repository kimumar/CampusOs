from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('campus_gigs','0006_run_indexes055'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[migrations.CreateModel(name='JobReport055j',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('created_at',models.DateTimeField(auto_now_add=True)),
        ('status',models.CharField(choices=[('pending','Pending'),('confirmed_closed','Confirmed closed'),('dismissed','Dismissed')],default='pending',max_length=24)),
        ('reviewed_at',models.DateTimeField(blank=True,null=True)),
        ('job',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='student_reports055j',to='campus_gigs.jobopportunity')),
        ('reporter',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='job_reports055j',to=settings.AUTH_USER_MODEL)),
        ('reviewed_by',models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.SET_NULL,related_name='reviewed_job_reports055j',to=settings.AUTH_USER_MODEL)),
    ],options={'constraints':[models.UniqueConstraint(fields=('job','reporter'),name='gigs055j_report_unique')],'indexes':[models.Index(fields=['status','created_at'],name='gigs055j_report_queue')]})]
