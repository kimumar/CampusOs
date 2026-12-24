from django.db import migrations,models
import django.db.models.deletion as deletion
class Migration(migrations.Migration):
    dependencies=[('cwic','0019_browser_identity055f')]
    operations=[migrations.CreateModel(name='AppleRiskReceipt',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('encrypted_receipt',models.TextField()),('created_at',models.DateTimeField()),('expires_at',models.DateTimeField(db_index=True)),('next_due',models.DateTimeField(db_index=True)),('metric',models.PositiveIntegerField(blank=True,null=True)),('failures',models.PositiveSmallIntegerField(default=0)),('last_error',models.CharField(blank=True,max_length=60)),('key',models.OneToOneField(on_delete=deletion.CASCADE,to='cwic.appleattestedkey'))])]
