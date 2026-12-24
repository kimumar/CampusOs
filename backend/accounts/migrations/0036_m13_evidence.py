from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as d

class Migration(migrations.Migration):
    dependencies=[('accounts','0035_m12_service_lifecycle')]
    operations=[migrations.CreateModel(name='SettledPaymentEvidenceM13',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('provider',models.CharField(max_length=12)),('source_id',models.PositiveBigIntegerField()),('settlement_id',models.PositiveBigIntegerField()),
        ('user',models.ForeignKey(on_delete=d.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL)),('gross_kobo',models.PositiveBigIntegerField()),('net_kobo',models.PositiveBigIntegerField()),('service_start',models.DateTimeField()),('service_end',models.DateTimeField()),('bank_at',models.DateTimeField()),('captured_at',models.DateTimeField(auto_now_add=True))],options={'constraints':[
        models.UniqueConstraint(fields=['provider','source_id'],name='m13_evidence_once'),models.CheckConstraint(condition=models.Q(provider__in=['paystack','google']),name='m13_known_provider'),models.CheckConstraint(condition=models.Q(net_kobo__gt=0,net_kobo__lte=models.F('gross_kobo'),service_end__gt=models.F('service_start')),name='m13_evidence_bounds')]})]
