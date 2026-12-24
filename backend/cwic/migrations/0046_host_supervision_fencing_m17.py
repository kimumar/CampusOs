from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('cwic', '0045_bootstrap_publisher_provenance056aa')]

    operations = [
        migrations.AddField(
            model_name='operationrun', name='lease_fencing_token',
            field=models.PositiveBigIntegerField(default=0),
        ),
        migrations.AddField(
            model_name='operationrun', name='lease_host',
            field=models.CharField(blank=True, max_length=64),
        ),
        migrations.AddField(
            model_name='operationrun', name='lease_host_fencing_token',
            field=models.PositiveBigIntegerField(default=0),
        ),
        migrations.CreateModel(
            name='HostSupervisorLeaseM17',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('scope', models.CharField(max_length=96, unique=True)),
                ('host_id', models.CharField(db_index=True, max_length=64)),
                ('process_id', models.PositiveBigIntegerField()),
                ('instance_id', models.CharField(max_length=64)),
                ('lease_id', models.CharField(max_length=64)),
                ('fencing_token', models.PositiveBigIntegerField(default=0)),
                ('heartbeat_at', models.DateTimeField(db_index=True)),
                ('lease_until', models.DateTimeField(db_index=True)),
                ('state', models.CharField(choices=[('active', 'Active'), ('released', 'Released')], default='active', max_length=12)),
                ('metadata', models.JSONField(default=dict)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={'indexes': [models.Index(fields=['state', 'lease_until'], name='cwic_host_m17_live')],
                     'constraints': [models.CheckConstraint(condition=models.Q(('fencing_token__gte', 1)), name='cwic_host_m17_fence_positive'), models.CheckConstraint(condition=models.Q(('state__in', ['active', 'released'])), name='cwic_host_m17_state')]},
        ),
    ]
