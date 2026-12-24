from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('accounts','0057_provider_credit_r94')]
    operations = [migrations.CreateModel(name='AuthThrottleBucketR95', fields=[
        ('key', models.CharField(max_length=64, primary_key=True, serialize=False)),
        ('expires_at', models.DateTimeField(db_index=True)),
        ('count', models.PositiveIntegerField(default=0)),
        ('events', models.JSONField(default=list)),
    ])]
