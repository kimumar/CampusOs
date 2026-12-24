from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0053_m15_case_allocation_r74')]
    operations=[migrations.CreateModel(name='DashboardLayoutR86',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('revision',models.PositiveBigIntegerField(default=1)),('layout',models.JSONField(default=dict)),
        ('updated_at',models.DateTimeField(auto_now=True)),
        ('user',models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,related_name='dashboard_layout_r86',to=settings.AUTH_USER_MODEL)),
    ])]
