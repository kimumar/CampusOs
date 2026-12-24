from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as deletion
class Migration(migrations.Migration):
    dependencies=[('cwic','0017_trust055d'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name='TrustAccountState',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('entitlement_version',models.PositiveBigIntegerField(default=1)),('user',models.OneToOneField(on_delete=deletion.CASCADE,to=settings.AUTH_USER_MODEL))]),
        migrations.CreateModel(name='OwnerMFABootstrap',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('digest',models.CharField(max_length=64)),('expires_at',models.DateTimeField()),('attempts',models.PositiveSmallIntegerField(default=0)),('created_at',models.DateTimeField(auto_now=True)),('user',models.OneToOneField(on_delete=deletion.CASCADE,to=settings.AUTH_USER_MODEL))]),
        migrations.CreateModel(name='AndroidKeyAttestation',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('key_id',models.CharField(max_length=64,unique=True)),('level',models.CharField(max_length=12)),('serials',models.JSONField(default=list)),('expires_at',models.DateTimeField(db_index=True)),('checked_at',models.DateTimeField(auto_now=True))]),
        migrations.CreateModel(name='TrialIdentity',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('digest',models.CharField(max_length=64,unique=True)),('first_account',models.UUIDField()),('created_at',models.DateTimeField(auto_now_add=True))]),
    ]
