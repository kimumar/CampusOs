from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('accounts', '0067_approved_price_defaults_r132')]
    operations = [
        migrations.CreateModel(
            name='AIQuotaBucketM25B',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kind', models.CharField(max_length=24)),
                ('window_start', models.DateField()),
                ('used', models.PositiveSmallIntegerField(default=0)),
                ('request_hashes', models.JSONField(default=list)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='ai_quota_buckets_m25b', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'constraints': [
                    models.UniqueConstraint(fields=('user', 'kind', 'window_start'), name='m25b_ai_quota_bucket_once'),
                    models.CheckConstraint(condition=models.Q(('kind__in', ['core_daily', 'generation_daily', 'generation_monthly'])), name='m25b_ai_quota_kind'),
                    models.CheckConstraint(condition=models.Q(('used__lte', 200)), name='m25b_ai_quota_used_bound'),
                ],
            },
        ),
    ]
