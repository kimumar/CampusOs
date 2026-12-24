from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('cwic','0041_worklife_health_history056')]
    operations=[migrations.CreateModel(name='DailyInsight056',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('title',models.CharField(max_length=64)),('body',models.CharField(max_length=160)),
        ('publisher',models.CharField(max_length=80)),('source_url',models.URLField(max_length=2048)),
        ('published_at',models.DateTimeField()),('expires_at',models.DateTimeField()),
        ('approved',models.BooleanField(default=False))])]
