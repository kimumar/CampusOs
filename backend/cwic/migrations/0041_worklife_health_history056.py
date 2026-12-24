from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('cwic','0040_publisher_directory056')]
    operations=[migrations.CreateModel(name='WorkLifeLinkDay056',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('day',models.DateField()),('checked_at',models.DateTimeField()),('url_digest',models.CharField(max_length=64)),('status',models.CharField(max_length=16)),
        ('tool',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,to='cwic.worklifetool'))],options={'constraints':[models.UniqueConstraint(fields=['tool','day'],name='cwic_worklife_day056_once')]})]
