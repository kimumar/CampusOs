from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as d

class Migration(migrations.Migration):
    dependencies=[('accounts','0037_m13_referral_binding')]
    operations=[migrations.CreateModel(name='WithdrawalMinimumActivationM14',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('policy',models.ForeignKey(on_delete=d.PROTECT,related_name='+',to='accounts.businesspolicym09')),
        ('minimum_kobo',models.PositiveBigIntegerField()),('actor',models.ForeignKey(on_delete=d.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL)),
        ('reason',models.CharField(max_length=240)),('activated_at',models.DateTimeField(auto_now_add=True))],options={'constraints':[models.CheckConstraint(condition=models.Q(minimum_kobo__gte=1,minimum_kobo__lte=1000000000),name='m14_minimum_activation_bounds')]}),
        migrations.AddField(model_name='studentwithdrawalm01',name='minimum_kobo_at_request',field=models.PositiveBigIntegerField(default=100000,editable=False)),
        migrations.AddField(model_name='studentwithdrawalm01',name='minimum_activation',field=models.ForeignKey(null=True,blank=True,on_delete=d.PROTECT,related_name='+',editable=False,to='accounts.withdrawalminimumactivationm14')),
        migrations.RemoveConstraint(model_name='studentwithdrawalm01',name='cw_m01_withdraw_minimum'),
        migrations.AddConstraint(model_name='studentwithdrawalm01',constraint=models.CheckConstraint(condition=models.Q(amount_kobo__gte=models.F('minimum_kobo_at_request'),minimum_kobo_at_request__gte=1),name='m14_withdraw_minimum')),
        migrations.AddConstraint(model_name='studentwithdrawalm01',constraint=models.CheckConstraint(condition=(models.Q(minimum_activation__isnull=False)|models.Q(minimum_kobo_at_request=100000)),name='m14_withdraw_legacy_floor'))]
