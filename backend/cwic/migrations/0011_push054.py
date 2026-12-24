from django.db import migrations,models
import django.db.models.deletion as deletion
class Migration(migrations.Migration):
    dependencies=[('cwic','0010_integrations054')]
    operations=[migrations.CreateModel(name='PushEndpoint',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('token',models.CharField(max_length=1024,unique=True)),('active',models.BooleanField(default=True)),('updated_at',models.DateTimeField(auto_now=True)),('last_sent_at',models.DateTimeField(blank=True,null=True)),('session',models.OneToOneField(on_delete=deletion.CASCADE,to='cwic.trustedsession'))]),migrations.CreateModel(name='PushCursor',fields=[('id',models.PositiveSmallIntegerField(default=1,editable=False,primary_key=True,serialize=False)),('event_id',models.PositiveBigIntegerField(default=0)),('endpoint_id',models.PositiveBigIntegerField(default=0))])]
