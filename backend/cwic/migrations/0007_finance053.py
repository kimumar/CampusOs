from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('cwic','0006_operations052'),('accounts','0013_reward_program050')]
    operations=[
        migrations.CreateModel(name='BankSettlement',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('reference',models.CharField(max_length=120,unique=True)),('bank_reference',models.CharField(max_length=120,unique=True)),('settled_at',models.DateTimeField()),('gross_kobo',models.PositiveBigIntegerField()),('fee_kobo',models.PositiveBigIntegerField()),('net_kobo',models.PositiveBigIntegerField()),('evidence_sha256',models.CharField(max_length=64)),('recorded_by',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),('created_at',models.DateTimeField(auto_now_add=True))],options={'constraints':[models.CheckConstraint(condition=models.Q(('gross_kobo',models.F('fee_kobo')+models.F('net_kobo')),('gross_kobo__gt',0)),name='cwic_bank_settlement_balanced')]}),
        migrations.CreateModel(name='BankSettlementPayment',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('settlement',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='payments',to='cwic.banksettlement')),('payment',models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,to='accounts.subscriptionpayment'))]),
        migrations.CreateModel(name='ExpenseEvidence',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('reference',models.CharField(max_length=120,unique=True)),('supplier',models.CharField(max_length=160)),('account',models.CharField(max_length=80)),('amount_kobo',models.PositiveBigIntegerField()),('paid_at',models.DateTimeField()),('evidence_sha256',models.CharField(max_length=64)),('recorded_by',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),('created_at',models.DateTimeField(auto_now_add=True))]),
    ]
