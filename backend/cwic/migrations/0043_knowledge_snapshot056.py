from django.db import migrations,models

class Migration(migrations.Migration):
    dependencies=[('cwic','0042_daily_insight056')]
    operations=[migrations.CreateModel(name='KnowledgeSnapshot056',fields=[
        ('feed_key',models.CharField(max_length=64,primary_key=True,serialize=False)),
        ('grant',models.CharField(max_length=64)),('publisher',models.CharField(max_length=60)),
        ('checked_at',models.DateTimeField()),('status',models.CharField(max_length=16)),
        ('rows',models.JSONField(default=list)),('rejected',models.PositiveIntegerField(default=0))])]
