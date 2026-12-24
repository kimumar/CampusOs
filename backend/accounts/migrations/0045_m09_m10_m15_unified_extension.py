from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion as d


def backfill_commercial_net(apps, schema_editor):
    Settlement = apps.get_model('accounts', 'CommercialSettlementM15')
    for row in Settlement.objects.all().iterator():
        row.tax_kobo = 0
        row.direct_cost_kobo = 0
        row.eligible_net_kobo = row.amount_kobo
        row.save(update_fields=['tax_kobo', 'direct_cost_kobo', 'eligible_net_kobo'])


class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0044_m14_reversal_receivable'),
        ('cwic', '0046_host_supervision_fencing_m17'),
    ]

    operations = [
        migrations.AddField(model_name='commercerenewalm01', name='plan_amount_kobo', field=models.PositiveBigIntegerField(default=100000, editable=False)),
        migrations.RemoveConstraint(model_name='commercialsettlementm15', name='m15_collected_amount_bounds'),
        migrations.AlterField(
            model_name='commercialsettlementm15', name='agreement',
            field=models.ForeignKey(on_delete=d.PROTECT, related_name='settlements', to='accounts.commercialagreementm15'),
        ),
        migrations.AddField(
            model_name='commercialsettlementm15', name='tax_kobo',
            field=models.PositiveBigIntegerField(default=0),
        ),
        migrations.AddField(
            model_name='commercialsettlementm15', name='direct_cost_kobo',
            field=models.PositiveBigIntegerField(default=0),
        ),
        migrations.AddField(
            model_name='commercialsettlementm15', name='eligible_net_kobo',
            field=models.PositiveBigIntegerField(default=0),
        ),
        migrations.AddField(
            model_name='commercialsettlementm15', name='tax_movement',
            field=models.OneToOneField(blank=True, null=True, on_delete=d.PROTECT, related_name='+', to='cwic.bankmovement055m'),
        ),
        migrations.AddField(
            model_name='commercialsettlementm15', name='direct_cost_movement',
            field=models.OneToOneField(blank=True, null=True, on_delete=d.PROTECT, related_name='+', to='cwic.bankmovement055m'),
        ),
        migrations.RunPython(backfill_commercial_net, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='commercialsettlementm15',
            constraint=models.CheckConstraint(condition=models.Q(amount_kobo__gt=0, tax_kobo__lte=models.F('amount_kobo'), direct_cost_kobo__lte=models.F('amount_kobo'), eligible_net_kobo__lte=models.F('amount_kobo'), commission_kobo__lte=models.F('eligible_net_kobo')), name='m15_collected_amount_bounds'),
        ),
        migrations.CreateModel(
            name='BusinessPolicySyncM09',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('consumer', models.CharField(max_length=24)),
                ('configuration_sha256', models.CharField(max_length=64)),
                ('state', models.CharField(db_index=True, default='pending', max_length=12)),
                ('attempts', models.PositiveSmallIntegerField(default=0)),
                ('last_error', models.CharField(blank=True, max_length=120)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('synced_at', models.DateTimeField(blank=True, null=True)),
                ('policy', models.ForeignKey(on_delete=d.PROTECT, related_name='consumer_syncs', to='accounts.businesspolicym09')),
            ],
            options={'indexes':[models.Index(fields=['state','created_at'], name='m09_policy_sync_pending')], 'constraints':[models.UniqueConstraint(fields=('policy','consumer'), name='m09_policy_consumer_once'), models.CheckConstraint(condition=models.Q(state__in=['pending','synced','review']), name='m09_policy_sync_state')]},
        ),
        migrations.CreateModel(
            name='ProviderPriceChangeM10',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('provider', models.CharField(choices=[('google','Google Play'),('paystack','Paystack')], max_length=12)),
                ('state', models.CharField(choices=[('prepared','Prepared'),('applying','Applying'),('confirmed','Confirmed'),('review','Review'),('failed','Failed'),('migration_requested','Legacy cohort migration requested')], db_index=True, default='prepared', max_length=24)),
                ('requested_intro_kobo', models.PositiveBigIntegerField()),
                ('requested_monthly_kobo', models.PositiveBigIntegerField()),
                ('before_snapshot', models.JSONField(default=dict)),
                ('after_snapshot', models.JSONField(default=dict)),
                ('provider_response_sha256', models.CharField(blank=True, max_length=64)),
                ('readback_sha256', models.CharField(blank=True, max_length=64)),
                ('reason', models.CharField(max_length=240)),
                ('error_class', models.CharField(blank=True, max_length=100)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('applied_at', models.DateTimeField(blank=True, null=True)),
                ('verified_at', models.DateTimeField(blank=True, null=True)),
                ('actor', models.ForeignKey(on_delete=d.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('policy', models.ForeignKey(on_delete=d.PROTECT, related_name='provider_price_changes', to='accounts.businesspolicym09')),
            ],
            options={'indexes':[models.Index(fields=['provider','state','created_at'], name='m10_provider_price_state')], 'constraints':[models.UniqueConstraint(fields=('policy','provider'), name='m10_provider_policy_once'), models.CheckConstraint(condition=models.Q(requested_intro_kobo__gt=0, requested_monthly_kobo__gt=0, requested_intro_kobo__lte=models.F('requested_monthly_kobo')), name='m10_price_bounds'), models.CheckConstraint(condition=models.Q(state__in=['prepared','applying','confirmed','review','failed','migration_requested']), name='m10_price_state')]},
        ),
        migrations.CreateModel(
            name='CommercialPromotionM15',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('code', models.CharField(max_length=32, unique=True)),
                ('title', models.CharField(max_length=120)),
                ('discount_bps', models.PositiveSmallIntegerField(default=0)),
                ('fixed_discount_kobo', models.PositiveBigIntegerField(default=0)),
                ('budget_kobo', models.PositiveBigIntegerField()),
                ('reserved_kobo', models.PositiveBigIntegerField(default=0)),
                ('spent_kobo', models.PositiveBigIntegerField(default=0)),
                ('max_redemptions', models.PositiveIntegerField(default=1)),
                ('max_per_user', models.PositiveSmallIntegerField(default=1)),
                ('starts_at', models.DateTimeField()),
                ('ends_at', models.DateTimeField()),
                ('state', models.CharField(choices=[('draft','Draft'),('active','Active'),('paused','Paused'),('ended','Ended')], db_index=True, default='draft', max_length=12)),
                ('reason', models.CharField(max_length=240)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('created_by', models.ForeignKey(on_delete=d.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('policy', models.ForeignKey(on_delete=d.PROTECT, related_name='+', to='accounts.businesspolicym09')),
            ],
            options={'indexes':[models.Index(fields=['state','starts_at','ends_at'], name='m15_promo_live_idx')], 'constraints':[models.CheckConstraint(condition=models.Q(discount_bps__lte=10000), name='m15_promo_bps_bounds'), models.CheckConstraint(condition=models.Q(max_redemptions__gt=0, max_per_user__gt=0), name='m15_promo_count_bounds'), models.CheckConstraint(condition=models.Q(ends_at__gt=models.F('starts_at')), name='m15_promo_window'), models.CheckConstraint(condition=models.Q(spent_kobo__lte=models.F('budget_kobo'), reserved_kobo__lte=models.F('budget_kobo')), name='m15_promo_budget_bounds'), models.CheckConstraint(condition=models.Q(state__in=['draft','active','paused','ended']), name='m15_promo_state')]},
        ),
        migrations.CreateModel(
            name='CommercialPromotionRedemptionM15',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('reference', models.CharField(max_length=120, unique=True)),
                ('base_amount_kobo', models.PositiveBigIntegerField()),
                ('discount_kobo', models.PositiveBigIntegerField()),
                ('charged_amount_kobo', models.PositiveBigIntegerField()),
                ('reversed_kobo', models.PositiveBigIntegerField(default=0)),
                ('state', models.CharField(choices=[('reserved','Reserved'),('settled','Settled'),('released','Released'),('reversed','Reversed'),('review','Review')], db_index=True, default='reserved', max_length=12)),
                ('expires_at', models.DateTimeField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('settled_at', models.DateTimeField(blank=True, null=True)),
                ('last_reconciled_at', models.DateTimeField(blank=True, null=True)),
                ('campaign', models.ForeignKey(on_delete=d.PROTECT, related_name='redemptions', to='accounts.commercialpromotionm15')),
                ('payment', models.OneToOneField(blank=True, null=True, on_delete=d.PROTECT, related_name='+', to='accounts.subscriptionpayment')),
                ('user', models.ForeignKey(on_delete=d.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={'indexes':[models.Index(fields=['state','expires_at'], name='m15_promo_reserved_idx')], 'constraints':[models.CheckConstraint(condition=models.Q(base_amount_kobo__gt=0, discount_kobo__gt=0, discount_kobo__lt=models.F('base_amount_kobo'), charged_amount_kobo__gt=0), name='m15_promo_redemption_amounts'), models.CheckConstraint(condition=models.Q(reversed_kobo__lte=models.F('discount_kobo')), name='m15_promo_reversal_bound'), models.CheckConstraint(condition=models.Q(state__in=['reserved','settled','released','reversed','review']), name='m15_promo_redemption_state')]},
        ),
    ]
