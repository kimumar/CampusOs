import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('accounts', '0049_m09_approved_monthly_700')]
    operations = [migrations.CreateModel(
        name='LegacyMobileSession',
        fields=[
            ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ('refresh_digest', models.CharField(max_length=64)),
            ('password_marker', models.CharField(max_length=64)),
            ('expires_at', models.DateTimeField(db_index=True)),
            ('revoked_at', models.DateTimeField(blank=True, null=True)),
            ('created_at', models.DateTimeField(auto_now_add=True)),
            ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='legacy_mobile_sessions', to=settings.AUTH_USER_MODEL)),
        ],
    )]
