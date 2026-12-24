from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0055_m15_zero_refund_r86')]
    operations=[
        migrations.AlterField(model_name='commercialsettlementm15',name='movement',field=models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,related_name='+',to='cwic.bankmovement055m')),
        migrations.AddField(model_name='commercialsettlementm15',name='zero_advance',field=models.OneToOneField(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,related_name='+',to='cwic.domainevent')),
        migrations.AddConstraint(model_name='commercialsettlementm15',constraint=models.CheckConstraint(condition=(models.Q(movement__isnull=False,zero_advance__isnull=True)|models.Q(movement__isnull=True,zero_advance__isnull=False)),name='m15_collection_exact_source_r87')),
    ]
