from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as deletion
import uuid

def pk():return ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID'))
class Migration(migrations.Migration):
    dependencies=[('cwic','0016_notice_discovery055c'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name='TrustIntegrity',fields=[pk(),('provider',models.CharField(max_length=12)),('expires_at',models.DateTimeField(db_index=True)),('checked_at',models.DateTimeField(auto_now=True)),('evidence',models.JSONField(default=dict)),('session',models.OneToOneField(on_delete=deletion.CASCADE,to='cwic.trustedsession'))]),
        migrations.CreateModel(name='AppleAttestedKey',fields=[pk(),('key_id',models.CharField(max_length=100,unique=True)),('public_key',models.TextField()),('counter',models.PositiveBigIntegerField(default=0)),('created_at',models.DateTimeField(auto_now_add=True)),('device',models.OneToOneField(on_delete=deletion.CASCADE,to='cwic.trusteddevice'))]),
        migrations.CreateModel(name='DeviceRecovery',fields=[pk(),('key_id',models.CharField(max_length=64)),('digest',models.CharField(max_length=64)),('password_marker',models.CharField(max_length=64)),('expires_at',models.DateTimeField()),('issued_at',models.DateTimeField()),('attempts',models.PositiveSmallIntegerField(default=0)),('user',models.OneToOneField(on_delete=deletion.CASCADE,to=settings.AUTH_USER_MODEL))]),
        migrations.CreateModel(name='OwnerMFA',fields=[pk(),('encrypted_secret',models.TextField()),('recovery_hashes',models.JSONField(default=list)),('last_step',models.BigIntegerField(default=-1)),('failures',models.PositiveSmallIntegerField(default=0)),('locked_until',models.DateTimeField(blank=True,null=True)),('generation',models.UUIDField(default=uuid.uuid4,editable=False)),('created_at',models.DateTimeField(auto_now_add=True)),('user',models.OneToOneField(on_delete=deletion.CASCADE,to=settings.AUTH_USER_MODEL))]),
    ]
