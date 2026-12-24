from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('accounts', '0027_m01_settlement_recovery')]
    operations = [migrations.CreateModel(name='UnmatchedGoogleNotificationM01', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('event_key', models.CharField(max_length=64, unique=True)),
        ('token_digest', models.CharField(max_length=64, db_index=True)),
        ('sandbox', models.BooleanField()),
        ('kind', models.CharField(max_length=32)),
        ('ciphertext', models.TextField(blank=True, editable=False)),
        ('state', models.CharField(max_length=16, default='waiting')),
        ('attempts', models.PositiveSmallIntegerField(default=0)),
        ('due_at', models.DateTimeField(db_index=True)),
        ('created_at', models.DateTimeField(auto_now_add=True)),
        ('updated_at', models.DateTimeField(auto_now=True)),
    ])]
