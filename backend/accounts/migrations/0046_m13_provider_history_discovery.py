from django.db import migrations,models
import django.db.models.deletion as d

class Migration(migrations.Migration):
    dependencies=[('accounts','0045_m09_m10_m15_unified_extension')]
    operations=[
        migrations.AddField(model_name='businesspolicysyncm09',name='projection_sha256',field=models.CharField(blank=True,max_length=64)),
        migrations.CreateModel(name='ProviderHistoryScanM13',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('next_page',models.PositiveIntegerField(default=1)),('state',models.CharField(db_index=True,default='active',max_length=12)),
            ('last_error',models.CharField(blank=True,max_length=100)),('last_scanned_at',models.DateTimeField(blank=True,null=True)),
            ('created_at',models.DateTimeField(auto_now_add=True)),('updated_at',models.DateTimeField(auto_now=True)),
            ('renewal',models.OneToOneField(on_delete=d.PROTECT,related_name='history_scan',to='accounts.commercerenewalm01')),
        ],options={'indexes':[models.Index(fields=['state','updated_at'],name='m13_history_scan_state_idx')], 'constraints':[models.CheckConstraint(condition=models.Q(next_page__gt=0),name='m13_history_page_positive'),models.CheckConstraint(condition=models.Q(state__in=['active','review','complete']),name='m13_history_scan_state')]}),
        migrations.CreateModel(name='ProviderHistoryObservationM13',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('provider',models.CharField(default='paystack',max_length=12)),('external_reference',models.CharField(max_length=120)),
            ('amount_kobo',models.PositiveBigIntegerField(default=0)),('provider_paid_at',models.DateTimeField(blank=True,null=True)),
            ('customer_sha256',models.CharField(max_length=64)),('plan_sha256',models.CharField(max_length=64)),
            ('snapshot_sha256',models.CharField(max_length=64)),('invoice_sha256',models.CharField(blank=True,max_length=64)),
            ('state',models.CharField(choices=[('review','Review'),('imported','Invoice queued for verification'),('ignored','Already represented')],db_index=True,default='review',max_length=12)),
            ('reason',models.CharField(max_length=120)),('created_at',models.DateTimeField(auto_now_add=True)),
            ('renewal',models.ForeignKey(on_delete=d.PROTECT,related_name='history_observations',to='accounts.commercerenewalm01')),
        ],options={'indexes':[models.Index(fields=['state','created_at'],name='m13_history_obs_state_idx')], 'constraints':[models.UniqueConstraint(fields=('provider','external_reference'),name='m13_history_ref_once'),models.CheckConstraint(condition=models.Q(state__in=['review','imported','ignored']),name='m13_history_observation_state')]}),
    ]
