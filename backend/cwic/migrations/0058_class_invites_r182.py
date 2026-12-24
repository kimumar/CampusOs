from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('cwic','0057_opportunity_institutions_r174'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name='ClassMembershipR182',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('level',models.CharField(max_length=40)),('joined_at',models.DateTimeField(auto_now_add=True)),('unit',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to='cwic.academicunit')),('user',models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,to=settings.AUTH_USER_MODEL))]),
        migrations.CreateModel(name='ClassInviteR182',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('token_sha256',models.CharField(max_length=64,unique=True)),('level',models.CharField(max_length=40)),('created_at',models.DateTimeField(auto_now_add=True)),('expires_at',models.DateTimeField()),('revoked_at',models.DateTimeField(blank=True,null=True)),('uses',models.PositiveIntegerField(default=0)),('grant',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,to='cwic.publishinggrant')),('unit',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to='cwic.academicunit'))],options={'indexes':[models.Index(fields=['grant','expires_at'],name='cwic_class_invite_r182')]}),
    ]
