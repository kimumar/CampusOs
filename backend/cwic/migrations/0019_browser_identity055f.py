from django.db import migrations,models
class Migration(migrations.Migration):
    dependencies=[('cwic','0018_trust055e')]
    operations=[migrations.CreateModel(name='BrowserIdentityFlow',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('nonce',models.CharField(max_length=43,unique=True)),('state',models.CharField(max_length=43,unique=True)),('provider',models.CharField(max_length=12)),('key_id',models.CharField(max_length=64)),('poll_digest',models.CharField(max_length=64)),('verifier',models.CharField(max_length=100,blank=True)),('encrypted_token',models.TextField(blank=True)),('status',models.CharField(max_length=12,default='pending')),('expires_at',models.DateTimeField(db_index=True))])]
