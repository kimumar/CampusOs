from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion as deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0031_m03_growth_campaigns'),('cwic','0045_bootstrap_publisher_provenance056aa')]
    operations=[
        migrations.AddField(model_name='studentuser',name='sponsored_until',field=models.DateTimeField(null=True,blank=True,editable=False)),
        migrations.CreateModel(name='SponsorM05',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('name',models.CharField(max_length=160)),('reference',models.CharField(max_length=80,unique=True)),('active',models.BooleanField(default=True)),
            ('created_by',models.ForeignKey(null=True,on_delete=deletion.SET_NULL,related_name='+',to=settings.AUTH_USER_MODEL)),('created_at',models.DateTimeField(auto_now_add=True))]),
        migrations.CreateModel(name='SponsorshipAgreementM05',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('sponsor',models.ForeignKey(on_delete=deletion.PROTECT,related_name='agreements',to='accounts.sponsorm05')),
            ('university',models.ForeignKey(on_delete=deletion.PROTECT,to='cwic.university')),
            ('reference',models.CharField(max_length=80,unique=True)),('seat_count',models.PositiveIntegerField()),('unit_kobo',models.PositiveBigIntegerField()),('contract_evidence',models.CharField(max_length=64)),('state',models.CharField(max_length=12,default='draft')),
            ('starts_at',models.DateTimeField(null=True,blank=True)),('ends_at',models.DateTimeField(null=True,blank=True)),
            ('movement',models.OneToOneField(null=True,blank=True,on_delete=deletion.PROTECT,to='cwic.bankmovement055m')),
            ('created_by',models.ForeignKey(null=True,on_delete=deletion.SET_NULL,related_name='+',to=settings.AUTH_USER_MODEL)),('created_at',models.DateTimeField(auto_now_add=True)),('revoked_at',models.DateTimeField(null=True,blank=True))],options={'constraints':[models.CheckConstraint(condition=models.Q(seat_count__gte=1,seat_count__lte=1000,unit_kobo__gt=0,unit_kobo__lte=100000000),name='m05_contract_bounds'),models.CheckConstraint(condition=models.Q(state__in=['draft','active','revoked']),name='m05_contract_state')]}),
        migrations.CreateModel(name='SponsoredSeatM05',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('agreement',models.ForeignKey(on_delete=deletion.PROTECT,related_name='seats',to='accounts.sponsorshipagreementm05')),
            ('user',models.ForeignKey(null=True,on_delete=deletion.SET_NULL,related_name='+',to=settings.AUTH_USER_MODEL)),
            ('allocated_by',models.ForeignKey(null=True,on_delete=deletion.SET_NULL,related_name='+',to=settings.AUTH_USER_MODEL)),
            ('allocated_at',models.DateTimeField(auto_now_add=True)),('revoked_at',models.DateTimeField(null=True,blank=True))],options={'constraints':[models.UniqueConstraint(fields=['agreement','user'],name='m05_seat_once')],'indexes':[models.Index(fields=['user','revoked_at'],name='m05_seat_user_active')]})]
