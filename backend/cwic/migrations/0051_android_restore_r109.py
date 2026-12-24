from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('cwic','0050_expiry_indexes_r98')]
    operations = [migrations.CreateModel(name='AndroidRestoreCredentialR109', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('credential_id',models.CharField(max_length=1024,unique=True)),
        ('public_key',models.BinaryField()), ('account_marker',models.CharField(max_length=64)),
        ('sign_count',models.PositiveBigIntegerField(default=0)), ('created_at',models.DateTimeField(auto_now_add=True)),
        ('expires_at',models.DateTimeField(db_index=True)),('revoked_at',models.DateTimeField(null=True,blank=True)),
        ('user',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,to=settings.AUTH_USER_MODEL)),
        ('device',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,to='cwic.trusteddevice')),
        ('source_session',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,to='cwic.trustedsession')),
    ], options={'indexes':[models.Index(fields=['user','device','revoked_at'],name='cw_restore_active_r109')]})]
