from django.conf import settings
from django.db import migrations,models
class Migration(migrations.Migration):
    dependencies=[('cwic','0004_academic_scope052')]
    operations=[
      migrations.AddField(model_name='circle',name='private',field=models.BooleanField(default=False)),
      migrations.CreateModel(name='CircleInvitation',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('digest',models.CharField(max_length=64,unique=True)),('expires_at',models.DateTimeField()),('used_at',models.DateTimeField(null=True,blank=True)),('circle',models.ForeignKey('cwic.circle',on_delete=models.CASCADE)),('invited',models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE))]),
      migrations.CreateModel(name='OpportunityApplication',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('status',models.CharField(max_length=20,default='saved',choices=[(s,s.title()) for s in ('saved','preparing','applied','accepted','rejected','withdrawn')])),('updated_at',models.DateTimeField(auto_now=True)),('user',models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)),('opportunity',models.ForeignKey('cwic.opportunity',on_delete=models.PROTECT))],options={'constraints':[models.UniqueConstraint(fields=['user','opportunity'],name='cwic_opp_application_unique')]}),
    ]
