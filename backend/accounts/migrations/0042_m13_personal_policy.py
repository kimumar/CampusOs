from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as d

class Migration(migrations.Migration):
    dependencies=[('accounts','0041_m11_scheduled_feature')]
    operations=[
        migrations.CreateModel(name='PersonalPolicyActivationM13',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('policy',models.ForeignKey(on_delete=d.PROTECT,related_name='+',to='accounts.businesspolicym09')),('actor',models.ForeignKey(on_delete=d.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL)),('reason',models.CharField(max_length=240)),('activated_at',models.DateTimeField(auto_now_add=True))]),
        migrations.AddField(model_name='referralpolicybindingm13',name='personal_activation',field=models.ForeignKey(blank=True,null=True,on_delete=d.PROTECT,related_name='+',editable=False,to='accounts.personalpolicyactivationm13')),
        migrations.AddField(model_name='studentcommissionm01',name='policy_binding',field=models.ForeignKey(blank=True,null=True,on_delete=d.PROTECT,related_name='+',editable=False,to='accounts.referralpolicybindingm13')),
    ]
