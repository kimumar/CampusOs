from django.db import migrations,models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0024_m01_google_live_order')]
    operations=[
        migrations.AddField(model_name='googlepurchasereservationm01',name='purchase_digest',field=models.CharField(blank=True,max_length=64)),
        migrations.AddField(model_name='googlepurchasem01',name='superseded_by',field=models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,related_name='replaced_purchases',to='accounts.googlepurchasem01')),
        migrations.AddField(model_name='googleorderm01',name='reconciled_at',field=models.DateTimeField(blank=True,db_index=True,null=True)),
        migrations.CreateModel(name='ProviderPlanIntentM01',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('mode',models.CharField(max_length=8,unique=True)),('name',models.CharField(max_length=100,unique=True)),('provider_code',models.CharField(blank=True,max_length=120)),('state',models.CharField(default='new',max_length=16)),('created_at',models.DateTimeField(auto_now_add=True)),('checked_at',models.DateTimeField(auto_now=True))]),
    ]
