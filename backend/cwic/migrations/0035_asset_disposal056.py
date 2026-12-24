from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion
class Migration(migrations.Migration):
    dependencies=[('cwic','0034_fixed_assets056'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[migrations.CreateModel(name='AssetDisposal056',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('disposed_at',models.DateTimeField()),('proceeds_kobo',models.PositiveBigIntegerField(default=0)),('depreciation_kobo',models.PositiveBigIntegerField()),('evidence_sha256',models.CharField(max_length=64)),('created_at',models.DateTimeField(auto_now_add=True)),
        ('asset',models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,related_name='disposal',to='cwic.fixedasset056')),
        ('journal',models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,to='cwic.journalentry')),
        ('bank_movement',models.OneToOneField(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,to='cwic.bankmovement055m')),
        ('reviewed_by',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),
    ])]
