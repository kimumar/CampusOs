from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as d

class Migration(migrations.Migration):
    dependencies=[('accounts','0046_m13_provider_history_discovery')]
    operations=[
        migrations.AddField(model_name='googlepurchasereservationm01',name='policy',field=models.ForeignKey(blank=True,null=True,on_delete=d.PROTECT,related_name='google_purchase_reservations',to='accounts.businesspolicym09')),
        migrations.AddField(model_name='googlepurchasereservationm01',name='intro_price_kobo',field=models.PositiveBigIntegerField(default=30000)),
        migrations.AddField(model_name='googlepurchasereservationm01',name='monthly_price_kobo',field=models.PositiveBigIntegerField(default=100000)),
        migrations.AddField(model_name='googlepurchasereservationm01',name='provider_readback_sha256',field=models.CharField(blank=True,max_length=64)),
    ]
