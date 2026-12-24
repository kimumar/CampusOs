from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as deletion

class Migration(migrations.Migration):
    dependencies=[('cwic','0014_completion055'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name='PayoutBankMatch',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('reference',models.CharField(max_length=120,unique=True)),('evidence_sha256',models.CharField(max_length=64)),('recorded_at',models.DateTimeField(auto_now_add=True)),('recorded_by',models.ForeignKey(on_delete=deletion.PROTECT,to=settings.AUTH_USER_MODEL)),('statement',models.OneToOneField(on_delete=deletion.PROTECT,to='cwic.bankstatementline'))]),
        migrations.CreateModel(name='PayoutBankReward',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('match',models.ForeignKey(on_delete=deletion.PROTECT,related_name='rewards',to='cwic.payoutbankmatch')),('reward',models.OneToOneField(on_delete=deletion.PROTECT,to='accounts.referralreward'))]),
        migrations.CreateModel(name='FinancialReportGrant',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('starts_at',models.DateTimeField()),('expires_at',models.DateTimeField()),('period_start',models.DateTimeField()),('period_end',models.DateTimeField()),('active',models.BooleanField(default=True)),('granted_by',models.ForeignKey(on_delete=deletion.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL)),('user',models.OneToOneField(on_delete=deletion.CASCADE,to=settings.AUTH_USER_MODEL))]),
        migrations.CreateModel(name='MembershipTransition',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('previous_scope',models.JSONField(default=dict)),('new_scope',models.JSONField(default=dict)),('reason',models.CharField(max_length=500)),('created_at',models.DateTimeField(auto_now_add=True)),('actor',models.ForeignKey(on_delete=deletion.PROTECT,to=settings.AUTH_USER_MODEL)),('membership',models.ForeignKey(on_delete=deletion.PROTECT,to='cwic.academicmembership'))]),
    ]
