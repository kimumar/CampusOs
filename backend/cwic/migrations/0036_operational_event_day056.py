from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('cwic', '0035_asset_disposal056')]
    operations = [migrations.CreateModel(name='OperationalEventDay056', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('day', models.DateField()), ('kind', models.CharField(max_length=100)),
        ('count', models.PositiveBigIntegerField(default=0)),
    ], options={'constraints': [models.UniqueConstraint(fields=('day', 'kind'), name='cwic_op_event_day056_once')]})]
