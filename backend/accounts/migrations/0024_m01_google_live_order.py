from django.db import migrations,models
from django.conf import settings
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0023_m01_paystack_live_invoice')]
    operations=[
        migrations.AddField(model_name='studentuser',name='google_paid_until',field=models.DateTimeField(blank=True,editable=False,null=True)),
        migrations.CreateModel(name='GooglePurchaseReservationM01',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('offer',models.CharField(blank=True,max_length=40)),('state',models.CharField(default='open',max_length=16)),('created_at',models.DateTimeField(auto_now_add=True)),('user',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL))],options={'constraints':[models.UniqueConstraint(fields=('user',),condition=models.Q(state='open'),name='cw_m01_one_google_open')]}),
        migrations.CreateModel(name='GooglePurchaseM01',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('ciphertext',models.TextField(editable=False)),('checked_at',models.DateTimeField(auto_now=True,db_index=True)),('latest_order',models.CharField(blank=True,max_length=120)),('receipt',models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,to='accounts.commercereceiptm01'))]),
        migrations.CreateModel(name='GoogleOrderM01',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('order_id',models.CharField(max_length=120,unique=True)),('amount_kobo',models.PositiveBigIntegerField()),('tax_kobo',models.PositiveBigIntegerField(default=0)),('developer_net_kobo',models.PositiveBigIntegerField(blank=True,null=True)),('refund_kobo',models.PositiveBigIntegerField(default=0)),('state',models.CharField(max_length=24)),('intro',models.BooleanField(default=False)),('service_start',models.DateTimeField()),('service_end',models.DateTimeField()),('event_at',models.DateTimeField()),('created_at',models.DateTimeField(auto_now_add=True)),('purchase',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to='accounts.googlepurchasem01'))]),
    ]
