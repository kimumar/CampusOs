from django.db import migrations,models
import django.db.models.deletion
from django.conf import settings

class Migration(migrations.Migration):
    dependencies=[('accounts','0026_m01_recovery_cases'),('cwic','0045_bootstrap_publisher_provenance056aa')]
    operations=[
        migrations.AddField(model_name='googleorderm01',name='reconciliation_attempt_at',field=models.DateTimeField(null=True,blank=True,db_index=True)),
        migrations.CreateModel(name='GoogleSettlementAllocationM01',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('gross_kobo',models.PositiveBigIntegerField()),('net_kobo',models.PositiveBigIntegerField()),('created_at',models.DateTimeField(auto_now_add=True)),('order',models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,to='accounts.googleorderm01')),('movement',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to='cwic.bankmovement055m'))],options={'constraints':[models.CheckConstraint(condition=models.Q(gross_kobo__gte=models.F('net_kobo'),net_kobo__gt=0),name='cw_m01_google_allocation_amount')]}),
        migrations.CreateModel(name='StudentRecoveryReceiptM01',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('amount_kobo',models.PositiveBigIntegerField()),('created_at',models.DateTimeField(auto_now_add=True)),('referrer',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),('movement',models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,to='cwic.bankmovement055m'))]),
    ]
