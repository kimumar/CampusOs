from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as deletion

def pk():return ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID'))
def actor(name='reviewed_by'):return (name,models.ForeignKey(on_delete=deletion.PROTECT,to=settings.AUTH_USER_MODEL))
def digest():return ('evidence_sha256',models.CharField(max_length=64))
def created():return ('created_at',models.DateTimeField(auto_now_add=True))
class Migration(migrations.Migration):
    dependencies=[('cwic','0025_finance055l'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.RemoveConstraint(model_name='banksettlement',name='cwic_bank_settlement_balanced'),
        migrations.AddField(model_name='banksettlement',name='deduction_kobo',field=models.PositiveBigIntegerField(default=0)),
        migrations.AddConstraint(model_name='banksettlement',constraint=models.CheckConstraint(condition=models.Q(gross_kobo=models.F('fee_kobo')+models.F('net_kobo')+models.F('deduction_kobo'),gross_kobo__gt=0),name='cwic_bank_settlement_balanced')),
        migrations.CreateModel(name='SettlementReversal055m',fields=[pk(),('settlement',models.ForeignKey(on_delete=deletion.PROTECT,related_name='deductions055m',to='cwic.banksettlement')),('reversal',models.OneToOneField(on_delete=deletion.PROTECT,to='cwic.paymentreversal055k'))]),
        migrations.CreateModel(name='BankBalanceProof055m',fields=[pk(),('period_start',models.DateTimeField()),('period_end',models.DateTimeField(unique=True)),('opening_kobo',models.BigIntegerField()),('closing_kobo',models.BigIntegerField()),('movement_kobo',models.BigIntegerField()),('statement_digest',models.CharField(max_length=64)),digest(),actor(),created()],options={'constraints':[models.CheckConstraint(condition=models.Q(period_start__lt=models.F('period_end')),name='cwic_bankproof055m_period')]}),
        migrations.CreateModel(name='BankMovement055m',fields=[pk(),('statement',models.OneToOneField(on_delete=deletion.PROTECT,to='cwic.bankstatementline')),('journal',models.OneToOneField(on_delete=deletion.PROTECT,to='cwic.journalentry')),('kind',models.CharField(max_length=32)),('partner',models.ForeignKey(blank=True,null=True,on_delete=deletion.PROTECT,to='accounts.referralpartner')),digest(),actor(),created()]),
        migrations.CreateModel(name='ExpenseFX055m',fields=[pk(),('expense',models.OneToOneField(on_delete=deletion.PROTECT,to='cwic.expenseevidence')),('currency',models.CharField(max_length=3)),('original_amount',models.CharField(max_length=24)),('rate_ngn',models.CharField(max_length=24)),digest(),actor(),created()]),
        migrations.CreateModel(name='PayoutApproval055m',fields=[pk(),('reference',models.CharField(max_length=80,unique=True)),('partner',models.ForeignKey(on_delete=deletion.PROTECT,to='accounts.referralpartner')),('items',models.JSONField(default=list)),('amount_kobo',models.PositiveBigIntegerField()),('recipient_code',models.CharField(blank=True,max_length=84)),('state',models.CharField(default='approved',max_length=24)),('provider_snapshot',models.JSONField(blank=True,default=dict)),digest(),actor('approved_by'),created(),('updated_at',models.DateTimeField(auto_now=True)),('bank_match',models.OneToOneField(blank=True,null=True,on_delete=deletion.PROTECT,to='cwic.payoutbankmatch'))]),
        migrations.AddConstraint(model_name='payoutapproval055m',constraint=models.UniqueConstraint(fields=('partner',),condition=models.Q(state__in=['approved','provider_verified']),name='cwic_payout055m_one_open')),
        migrations.CreateModel(name='ReversalPosting055m',fields=[pk(),('reversal',models.OneToOneField(on_delete=deletion.PROTECT,to='cwic.paymentreversal055k')),('posting_at',models.DateTimeField()),('reason',models.CharField(max_length=240)),actor(),created()]),
    ]
