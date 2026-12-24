from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('accounts', '0075_support_topic_r182')]
    operations = [
        migrations.RemoveConstraint(model_name='aiquotabucketm25b', name='m25b_ai_quota_used_bound'),
        migrations.AddConstraint(model_name='aiquotabucketm25b', constraint=models.CheckConstraint(condition=(models.Q(kind='core_daily', used__lte=500) | (~models.Q(kind='core_daily') & models.Q(used__lte=200))), name='m25b_ai_quota_used_bound')),
    ]
