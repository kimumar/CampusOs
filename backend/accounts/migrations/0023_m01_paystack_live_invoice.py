from django.db import migrations,models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0022_m01_google_notification')]
    operations=[migrations.CreateModel(name='PaystackRenewalInvoiceM01',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('invoice_code',models.CharField(max_length=120,unique=True)),('transaction_reference',models.CharField(max_length=120,unique=True)),
        ('provider_paid_at',models.DateTimeField(null=True,blank=True)),('state',models.CharField(max_length=16,default='pending')),
        ('attempts',models.PositiveSmallIntegerField(default=0)),('due_at',models.DateTimeField(db_index=True)),
        ('created_at',models.DateTimeField(auto_now_add=True)),('updated_at',models.DateTimeField(auto_now=True)),
        ('renewal',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to='accounts.commercerenewalm01')),
        ('payment',models.OneToOneField(null=True,blank=True,on_delete=django.db.models.deletion.PROTECT,to='accounts.subscriptionpayment')),
    ])]
