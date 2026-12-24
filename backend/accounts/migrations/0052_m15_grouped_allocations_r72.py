from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('accounts','0051_academic_quota_m24')]
    operations = [
        migrations.AlterField(model_name='commercialsettlementm15',name='movement',field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='+',to='cwic.bankmovement055m')),
        migrations.AddConstraint(model_name='commercialsettlementm15',constraint=models.UniqueConstraint(fields=['agreement','movement'],name='m15_agreement_movement_once')),
        migrations.AlterField(model_name='commercialrefundm15',name='movement',field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='+',to='cwic.bankmovement055m')),
        migrations.AddConstraint(model_name='commercialrefundm15',constraint=models.UniqueConstraint(fields=['settlement','movement'],name='m15_refund_movement_once')),
    ]
