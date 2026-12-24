from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0054_dashboard_layout_r86'),('cwic','0049_subscription_nonbank_clearing_r78')]
    operations=[
        migrations.AlterField(model_name='commercialrefundm15',name='movement',field=models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,related_name='+',to='cwic.bankmovement055m')),
        migrations.AddField(model_name='commercialrefundm15',name='zero_batch',field=models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,related_name='+',to='cwic.domainevent')),
        migrations.AddConstraint(model_name='commercialrefundm15',constraint=models.CheckConstraint(condition=(models.Q(movement__isnull=False,zero_batch__isnull=True)|models.Q(movement__isnull=True,zero_batch__isnull=False,provider_case__isnull=False)),name='m15_refund_exact_source_r86')),
        migrations.AddConstraint(model_name='commercialrefundm15',constraint=models.UniqueConstraint(fields=['settlement','zero_batch','provider_case'],condition=models.Q(zero_batch__isnull=False),name='m15_refund_zero_case_r86')),
    ]
