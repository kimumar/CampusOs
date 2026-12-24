from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0019_m01_unified_commerce'),('cwic','0045_bootstrap_publisher_provenance056aa')]
    operations=[migrations.CreateModel(name='StudentWithdrawalM01',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('amount_kobo',models.PositiveBigIntegerField()),('request_key',models.UUIDField()),
        ('state',models.CharField(max_length=16,default='requested',choices=[('requested','Requested'),('approved','Approved'),('paid','Paid'),('cancelled','Cancelled')])),
        ('created_at',models.DateTimeField(auto_now_add=True)),('updated_at',models.DateTimeField(auto_now=True)),('approved_at',models.DateTimeField(null=True,blank=True)),
        ('referrer',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='cash_withdrawals_m01',to=settings.AUTH_USER_MODEL)),
        ('approved_by',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,null=True,blank=True,related_name='approved_student_payouts_m01',to=settings.AUTH_USER_MODEL)),
        ('bank_movement',models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,null=True,blank=True,to='cwic.bankmovement055m')),
    ],options={'constraints':[
        models.CheckConstraint(condition=models.Q(amount_kobo__gte=100000),name='cw_m01_withdraw_minimum'),
        models.UniqueConstraint(fields=('referrer','request_key'),name='cw_m01_withdraw_idempotency'),
        models.UniqueConstraint(fields=('referrer',),condition=models.Q(state__in=['requested','approved']),name='cw_m01_withdraw_one_open'),
        models.CheckConstraint(condition=(models.Q(state='paid',bank_movement__isnull=False)|models.Q(state__in=['requested','approved','cancelled'],bank_movement__isnull=True)),name='cw_m01_withdraw_paid_evidence'),
    ]})]
