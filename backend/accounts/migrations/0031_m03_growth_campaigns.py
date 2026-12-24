from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion as deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0030_m03_server_growth'),('cwic','0045_bootstrap_publisher_provenance056aa')]
    operations=[migrations.CreateModel(name='GrowthCampaignM03',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('code',models.CharField(max_length=32,unique=True,editable=False)),
        ('promoter',models.ForeignKey(null=True,on_delete=deletion.SET_NULL,related_name='+',to=settings.AUTH_USER_MODEL)),
        ('unit',models.ForeignKey(on_delete=deletion.PROTECT,to='cwic.academicunit')),
        ('level',models.CharField(max_length=40)),('role',models.CharField(max_length=16)),('title',models.CharField(max_length=120)),
        ('state',models.CharField(max_length=12,default='pending')),('expires_at',models.DateTimeField()),
        ('created_by',models.ForeignKey(null=True,on_delete=deletion.SET_NULL,related_name='+',to=settings.AUTH_USER_MODEL)),
        ('created_at',models.DateTimeField(auto_now_add=True)),('accepted_at',models.DateTimeField(null=True,blank=True)),('revoked_at',models.DateTimeField(null=True,blank=True)),
    ],options={'constraints':[models.CheckConstraint(condition=models.Q(role__in=['ambassador','representative']),name='m03_campaign_role'),models.CheckConstraint(condition=models.Q(state__in=['pending','active','revoked']),name='m03_campaign_state')],'indexes':[models.Index(fields=['promoter','state','expires_at'],name='m03_campaign_promoter')]}),
    migrations.CreateModel(name='GrowthCampaignAttributionM03',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('user',models.OneToOneField(on_delete=deletion.CASCADE,to=settings.AUTH_USER_MODEL)),
        ('campaign',models.ForeignKey(on_delete=deletion.PROTECT,to='accounts.growthcampaignm03')),('created_at',models.DateTimeField(auto_now_add=True)),
    ])]
