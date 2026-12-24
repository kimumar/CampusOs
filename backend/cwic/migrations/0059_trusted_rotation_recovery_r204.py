from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('cwic','0058_class_invites_r182')]
    operations=[
        migrations.AddField(model_name='trustedsession',name='rotation_previous_digest',field=models.CharField(max_length=64,blank=True,default='')),
        migrations.AddField(model_name='trustedsession',name='rotation_operation_digest',field=models.CharField(max_length=64,blank=True,default='')),
        migrations.AddField(model_name='trustedsession',name='rotation_encrypted_refresh',field=models.TextField(blank=True,default='')),
    ]
