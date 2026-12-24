import uuid
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('accounts','0065_infra_reconcile_r112')]
    operations=[migrations.AddField(model_name='studentuser',name='browser_security_epoch',field=models.UUIDField(default=uuid.uuid4,editable=False))]
