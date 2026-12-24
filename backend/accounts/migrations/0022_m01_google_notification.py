from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0021_m01_payout_destination')]
    operations=[migrations.CreateModel(name='GoogleNotificationM01',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('event_key',models.CharField(max_length=64,unique=True)),('ciphertext',models.TextField(blank=True,editable=False)),
        ('kind',models.CharField(max_length=32)),('state',models.CharField(default='pending',max_length=16)),
        ('attempts',models.PositiveSmallIntegerField(default=0)),('due_at',models.DateTimeField(db_index=True)),
        ('lease_id',models.CharField(blank=True,max_length=32)),('lease_until',models.DateTimeField(blank=True,null=True)),
        ('created_at',models.DateTimeField(auto_now_add=True)),('updated_at',models.DateTimeField(auto_now=True)),
        ('receipt',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to='accounts.commercereceiptm01')),
    ])]
