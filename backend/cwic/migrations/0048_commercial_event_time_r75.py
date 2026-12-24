from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('cwic','0047_mixed_provider_batch_r72')]
    operations=[migrations.AddIndex(model_name='domainevent',index=models.Index(fields=['kind','created_at'],name='cwic_event_kind_time'))]
