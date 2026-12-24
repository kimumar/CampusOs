from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0013_reward_program050')]
    operations=[
        migrations.AlterField(model_name='subscriptionpayment',name='plan',field=models.CharField(max_length=16,choices=[('monthly','Monthly'),('quarterly','Quarterly')])),
        migrations.CreateModel(name='SubscriptionPolicyRevision',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('before',models.JSONField()),('after',models.JSONField()),('reason',models.CharField(max_length=240)),
            ('created_at',models.DateTimeField(auto_now_add=True)),
            ('actor',models.ForeignKey(null=True,on_delete=django.db.models.deletion.SET_NULL,to=settings.AUTH_USER_MODEL)),
        ]),
    ]
