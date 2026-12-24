from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('accounts','0052_m15_grouped_allocations_r72'),('cwic','0047_mixed_provider_batch_r72')]
    operations = [
        migrations.AddField(model_name='commercialrefundm15',name='provider_case',field=models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,related_name='+',to='cwic.providercase055l')),
        migrations.RemoveConstraint(model_name='commercialrefundm15',name='m15_refund_movement_once'),
        migrations.AddConstraint(model_name='commercialrefundm15',constraint=models.UniqueConstraint(fields=['settlement','movement'],condition=models.Q(provider_case__isnull=True),name='m15_refund_legacy_movement_once')),
        migrations.AddConstraint(model_name='commercialrefundm15',constraint=models.UniqueConstraint(fields=['settlement','movement','provider_case'],condition=models.Q(provider_case__isnull=False),name='m15_refund_case_movement_once')),
    ]
