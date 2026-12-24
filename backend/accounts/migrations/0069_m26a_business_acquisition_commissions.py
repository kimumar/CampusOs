from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


def seed_listing_policy(apps, schema_editor):
    Policy = apps.get_model('accounts', 'ListingCommissionPolicyM26A')
    if not Policy.objects.exists():
        Policy.objects.create(
            initial_kobo=200000,
            renewal_kobo=100000,
            renewal_limit=4,
            effective_at=django.utils.timezone.now(),
            actor=None,
            reason='R152 owner-approved LC02 default: ₦2,000 initial and ₦1,000 on four renewals',
        )


def unseed_listing_policy(apps, schema_editor):
    # Preserve financial policy history on rollback; schema rollback removes the table.
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0068_ai_quota_m25b'),
    ]

    operations = [
        migrations.CreateModel(
            name='ListingCommissionPolicyM26A',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('initial_kobo', models.PositiveBigIntegerField(default=200000)),
                ('renewal_kobo', models.PositiveBigIntegerField(default=100000)),
                ('renewal_limit', models.PositiveSmallIntegerField(default=4)),
                ('effective_at', models.DateTimeField(db_index=True)),
                ('reason', models.CharField(max_length=240)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('actor', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={'indexes': [models.Index(fields=['effective_at', '-id'], name='m26a_listing_policy_eff')]},
        ),
        migrations.CreateModel(
            name='BusinessAcquisitionM26A',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('business_identity_digest', models.CharField(max_length=64, unique=True)),
                ('verification_evidence_sha256', models.CharField(max_length=64)),
                ('approved_at', models.DateTimeField()),
                ('reason', models.CharField(max_length=240)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('approved_by', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('appointment', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='business_acquisitions_m26a', to='accounts.ambassadorappointmentm12')),
                ('source_lead', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='business_acquisition_m26a', to='accounts.commercialleadm15')),
            ],
            options={'indexes': [models.Index(fields=['appointment', 'created_at'], name='m26a_acq_appointment')]},
        ),
        migrations.CreateModel(
            name='BusinessAcquisitionAccountM26A',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('verification_evidence_sha256', models.CharField(max_length=64)),
                ('reason', models.CharField(max_length=240)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('acquisition', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='accounts', to='accounts.businessacquisitionm26a')),
                ('advertiser', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='business_acquisition_account_m26a', to=settings.AUTH_USER_MODEL)),
                ('approved_by', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={'indexes': [models.Index(fields=['acquisition', 'created_at'], name='m26a_acq_accounts')]},
        ),
        migrations.CreateModel(
            name='BusinessCampaignCommissionClaimM26A',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('campaign_identity', models.CharField(max_length=32, unique=True)),
                ('campaign_event_id', models.PositiveBigIntegerField(unique=True)),
                ('product_type', models.CharField(choices=[('listing', 'LC02 business/event listing'), ('university_ad', 'UAD02 university-targeted advertising')], max_length=20)),
                ('ordinal', models.PositiveSmallIntegerField()),
                ('gross_kobo', models.PositiveBigIntegerField()),
                ('commission_kobo', models.PositiveBigIntegerField(default=0)),
                ('settled_at', models.DateTimeField()),
                ('window_start', models.DateTimeField(blank=True, null=True)),
                ('window_end', models.DateTimeField(blank=True, null=True)),
                ('reason', models.CharField(choices=[('initial', 'Initial qualifying payment'), ('renewal', 'Qualifying renewal'), ('window_expired', 'Renewal outside UAD02 window'), ('cap_exhausted', 'LC02 renewal cap exhausted')], max_length=24)),
                ('metadata', models.JSONField(default=dict)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('acquisition', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='commission_claims', to='accounts.businessacquisitionm26a')),
                ('ledger_entry', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='m26a_campaign_claim', to='accounts.rewardledgerentrym14')),
                ('listing_policy', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='claims', to='accounts.listingcommissionpolicym26a')),
            ],
            options={'indexes': [models.Index(fields=['acquisition', 'settled_at'], name='m26a_claim_acq_date')]},
        ),
        migrations.AddConstraint(model_name='listingcommissionpolicym26a', constraint=models.CheckConstraint(condition=models.Q(('renewal_limit__lte', 4)), name='m26a_listing_renewal_cap')),
        migrations.AddConstraint(model_name='listingcommissionpolicym26a', constraint=models.CheckConstraint(condition=models.Q(('initial_kobo__lte', 1000000000)), name='m26a_listing_initial_bound')),
        migrations.AddConstraint(model_name='listingcommissionpolicym26a', constraint=models.CheckConstraint(condition=models.Q(('renewal_kobo__lte', 1000000000)), name='m26a_listing_renewal_bound')),
        migrations.AddConstraint(model_name='businesscampaigncommissionclaimm26a', constraint=models.UniqueConstraint(fields=('acquisition', 'product_type', 'ordinal'), name='m26a_acq_product_ordinal')),
        migrations.AddConstraint(model_name='businesscampaigncommissionclaimm26a', constraint=models.CheckConstraint(condition=models.Q(('ordinal__gte', 1)), name='m26a_claim_ordinal_positive')),
        migrations.AddConstraint(model_name='businesscampaigncommissionclaimm26a', constraint=models.CheckConstraint(condition=models.Q(('gross_kobo__gt', 0)), name='m26a_claim_gross_positive')),
        migrations.AddConstraint(model_name='businesscampaigncommissionclaimm26a', constraint=models.CheckConstraint(condition=models.Q(('commission_kobo__lte', models.F('gross_kobo'))), name='m26a_claim_commission_bound')),
        migrations.AddConstraint(model_name='businesscampaigncommissionclaimm26a', constraint=models.CheckConstraint(condition=(models.Q(('product_type', 'listing'), ('listing_policy__isnull', False), ('window_start__isnull', True), ('window_end__isnull', True)) | models.Q(('product_type', 'university_ad'), ('listing_policy__isnull', True), ('window_start__isnull', False), ('window_end__gt', models.F('window_start')))), name='m26a_claim_policy_window')),
        migrations.RunPython(seed_listing_policy, unseed_listing_policy),
    ]
