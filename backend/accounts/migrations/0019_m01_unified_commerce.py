from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('accounts','0018_m01_checkout_resolution')]
    operations = [
        migrations.CreateModel(name='CommerceReceiptM01', fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('provider',models.CharField(max_length=16)),('reference',models.CharField(max_length=120)),
            ('sandbox',models.BooleanField(default=True)),('amount_kobo',models.PositiveBigIntegerField(default=0)),
            ('state',models.CharField(default='verified',max_length=48)),('expires_at',models.DateTimeField(blank=True,null=True)),
            ('token_digest',models.CharField(blank=True,max_length=64)),('created_at',models.DateTimeField(auto_now_add=True)),
            ('checked_at',models.DateTimeField(auto_now=True)),
            ('user',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),
            ('payment',models.OneToOneField(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,to='accounts.subscriptionpayment')),
        ],options={'constraints':[models.UniqueConstraint(fields=('provider','reference'),name='cw_m01_provider_ref')]}),
        migrations.CreateModel(name='CommerceRenewalM01',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('provider_code',models.CharField(blank=True,max_length=120)),('state',models.CharField(default='creating',max_length=24)),
            ('consent_at',models.DateTimeField(auto_now_add=True)),('checked_at',models.DateTimeField(auto_now=True)),
            ('user',models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),
            ('receipt',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to='accounts.commercereceiptm01')),
        ]),
        migrations.CreateModel(name='StudentCommissionM01',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('period',models.PositiveSmallIntegerField()),('amount_kobo',models.PositiveIntegerField()),
            ('state',models.CharField(default='pending_settlement',max_length=24)),('created_at',models.DateTimeField(auto_now_add=True)),
            ('receipt',models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,to='accounts.commercereceiptm01')),
            ('referrer',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='cash_commissions_m01',to=settings.AUTH_USER_MODEL)),
        ]),
    ]
