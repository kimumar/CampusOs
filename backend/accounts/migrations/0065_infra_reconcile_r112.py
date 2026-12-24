from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('accounts', '0064_brain_state_r105')]
    operations = [migrations.AddField(model_name='infrastructureobservationr96',
        name='reconciliation_r112', field=models.JSONField(null=True, default=None, editable=False))]
