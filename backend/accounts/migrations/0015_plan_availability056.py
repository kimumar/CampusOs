from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0014_subscription_policy055i')]
    operations=[
        migrations.AddField(model_name='campusbusinesssettings',name='monthly_sales_enabled',field=models.BooleanField(default=True)),
        migrations.AddField(model_name='campusbusinesssettings',name='quarterly_sales_enabled',field=models.BooleanField(default=True)),
        migrations.CreateModel(name='PlanAvailabilityRevision056',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('before',models.JSONField()),('after',models.JSONField()),('created_at',models.DateTimeField(auto_now_add=True)),
            ('actor',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),
        ]),
    ]
