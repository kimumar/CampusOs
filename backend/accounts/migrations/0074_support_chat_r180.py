from django.db import migrations,models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0073_support_recent_r179')]
    operations=[
        migrations.AddField(model_name='supportticket',name='chat_request_id',field=models.UUIDField(null=True,blank=True)),
        migrations.AddField(model_name='supportticket',name='escalated_at',field=models.DateTimeField(null=True,blank=True)),
        migrations.AddConstraint(model_name='supportticket',constraint=models.UniqueConstraint(fields=['user','chat_request_id'],name='support_start_once_r180')),
        migrations.CreateModel(name='SupportMessageR180',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('source',models.CharField(max_length=12,choices=[('student','Student'),('automated','Automated'),('owner','Owner')])),('body',models.TextField(max_length=1500)),('request_id',models.CharField(max_length=80)),('created_at',models.DateTimeField(auto_now_add=True)),('ticket',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='chat_messages',to='accounts.supportticket'))],options={'constraints':[models.UniqueConstraint(fields=['ticket','request_id'],name='support_message_once_r180')],'indexes':[models.Index(fields=['ticket','id'],name='support_thread_order_r180')]})
    ]
