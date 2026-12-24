from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('cwic','0033_autonomous_sources056'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name='FixedAsset056',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('label',models.CharField(max_length=160)),('cost_kobo',models.PositiveBigIntegerField()),('residual_kobo',models.PositiveBigIntegerField(default=0)),('useful_life_days',models.PositiveIntegerField()),('available_at',models.DateTimeField()),('evidence_sha256',models.CharField(max_length=64)),('created_at',models.DateTimeField(auto_now_add=True)),
            ('movement',models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,to='cwic.bankmovement055m')),('reviewed_by',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL))],options={'constraints':[models.CheckConstraint(condition=models.Q(cost_kobo__gt=models.F('residual_kobo'),useful_life_days__gt=0,useful_life_days__lte=36525),name='cwic_asset056_terms')]}),
        migrations.CreateModel(name='AssetDepreciation056',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('cutoff',models.DateTimeField()),('amount_kobo',models.PositiveBigIntegerField()),('evidence_sha256',models.CharField(max_length=64)),('created_at',models.DateTimeField(auto_now_add=True)),
            ('asset',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='depreciation_posts',to='cwic.fixedasset056')),('journal',models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,to='cwic.journalentry')),('reviewed_by',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL))],options={'constraints':[models.UniqueConstraint(fields=('asset','cutoff'),name='cwic_asset056_cutoff'),models.CheckConstraint(condition=models.Q(amount_kobo__gt=0),name='cwic_asset056_positive')]})
    ]
