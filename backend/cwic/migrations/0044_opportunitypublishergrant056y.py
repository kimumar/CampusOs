from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('cwic','0043_knowledge_snapshot056'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[migrations.CreateModel(name='OpportunityPublisherGrant056Y',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('digest',models.CharField(max_length=64,unique=True)),('declaration',models.JSONField(default=dict)),
        ('active',models.BooleanField(default=True)),('created_at',models.DateTimeField(auto_now_add=True)),
        ('reviewed_by',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL))])]
