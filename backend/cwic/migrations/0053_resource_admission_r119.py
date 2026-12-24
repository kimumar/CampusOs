from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('cwic','0052_journal_indexes_r114')]
    operations=[migrations.CreateModel(name='ResourceAdmissionR119',fields=[
        ('key',models.CharField(max_length=96,primary_key=True,serialize=False)),
        ('window',models.BigIntegerField(default=0)),
        ('reserved_bytes',models.PositiveBigIntegerField(default=0)),
    ])]
