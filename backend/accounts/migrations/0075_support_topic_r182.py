from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('accounts','0074_support_chat_r180')]
    operations=[migrations.AddField(model_name='supportticket',name='chat_topic',field=models.CharField(max_length=32,blank=True,default=''))]
