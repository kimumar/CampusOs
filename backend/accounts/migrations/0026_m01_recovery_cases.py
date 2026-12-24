from django.db import migrations, models
import django.db.models.deletion
from django.conf import settings


class Migration(migrations.Migration):
    dependencies=[('accounts','0025_m01_provider_recovery')]
    operations=[
        migrations.AlterField(model_name='commercerenewalm01',name='user',field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),
        migrations.AddConstraint(model_name='commercerenewalm01',constraint=models.UniqueConstraint(fields=['user'],condition=~models.Q(state='cancelled'),name='cw_m01_one_live_agreement')),
        migrations.AddConstraint(model_name='commercerenewalm01',constraint=models.UniqueConstraint(fields=['provider_code'],condition=~models.Q(provider_code=''),name='cw_m01_unique_agreement_code')),
        migrations.CreateModel(name='CommerceRecoveryCaseM01',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('key',models.CharField(max_length=64,unique=True)),('provider',models.CharField(max_length=16)),('kind',models.CharField(max_length=40)),('identity_digest',models.CharField(max_length=64)),('reference',models.CharField(blank=True,max_length=120)),('state',models.CharField(db_index=True,default='open',max_length=16)),('occurrences',models.PositiveIntegerField(default=1)),('created_at',models.DateTimeField(auto_now_add=True)),('updated_at',models.DateTimeField(auto_now=True))]),
        migrations.CreateModel(name='CommerceScanCursorM01',fields=[('name',models.CharField(max_length=40,primary_key=True,serialize=False)),('cursor',models.TextField(blank=True,editable=False)),('window_start',models.BigIntegerField(default=0)),('window_end',models.BigIntegerField(default=0)),('updated_at',models.DateTimeField(auto_now=True))]),
    ]
