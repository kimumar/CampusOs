from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
class Migration(migrations.Migration):
    dependencies=[('cwic','0044_opportunitypublishergrant056y')]
    operations=[migrations.AlterField(model_name='opportunitypublishergrant056y',name='reviewed_by',field=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=django.db.models.deletion.PROTECT,null=True,blank=True))]
