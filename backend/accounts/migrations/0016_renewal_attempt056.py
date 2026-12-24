from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('accounts','0015_plan_availability056')]
    operations=[migrations.AddField(model_name='subscriptionemailpreference',name='last_attempt_at',field=models.DateTimeField(null=True,blank=True))]
