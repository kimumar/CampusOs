from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as deletion
class Migration(migrations.Migration):
    dependencies=[('cwic','0023_trust_lifecycle055h'),('accounts','0014_subscription_policy055i'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[migrations.CreateModel(name='PaymentReversal055k',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('reference',models.CharField(max_length=120,unique=True)),('kind',models.CharField(choices=[('refund','Refund'),('chargeback','Lost chargeback')],max_length=16)),
        ('amount_kobo',models.PositiveBigIntegerField()),('revenue_kobo',models.PositiveBigIntegerField()),('deferred_kobo',models.PositiveBigIntegerField()),('commission_kobo',models.PositiveBigIntegerField(default=0)),('commission_paid',models.BooleanField(default=False)),('clearing',models.CharField(default='provider_clearing',max_length=24)),('evidence_sha256',models.CharField(max_length=64)),('occurred_at',models.DateTimeField()),('recorded_at',models.DateTimeField(auto_now_add=True)),('entitlement_result',models.CharField(blank=True,max_length=40)),('payment',models.ForeignKey(on_delete=deletion.PROTECT,related_name='reversals055k',to='accounts.subscriptionpayment')),('recorded_by',models.ForeignKey(on_delete=deletion.PROTECT,to=settings.AUTH_USER_MODEL))]),
        migrations.CreateModel(name='FinancialAdjustment055k',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('reference',models.CharField(max_length=120,unique=True)),('reason',models.CharField(max_length=240)),('evidence_sha256',models.CharField(max_length=64)),('recorded_at',models.DateTimeField(auto_now_add=True)),('journal',models.OneToOneField(on_delete=deletion.PROTECT,to='cwic.journalentry')),('recorded_by',models.ForeignKey(on_delete=deletion.PROTECT,to=settings.AUTH_USER_MODEL))])]
