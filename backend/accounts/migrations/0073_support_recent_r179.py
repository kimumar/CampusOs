from django.db import migrations,models
class Migration(migrations.Migration):
    dependencies=[('accounts','0072_owner_listing_cap_r176')]
    operations=[migrations.AddIndex(model_name='supportticket',index=models.Index(fields=['-created_at','-id'],name='support_recent_r179'))]
